"""Rebuild the offline dashboard from an Olist source ZIP."""
import argparse
import json
import sqlite3
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
REV = 'd9e49802f3e92d09ee94ab9ccc5e457f207a8959'
URL = f'https://github.com/olist/work-at-olist-data/archive/{REV}.zip'
FIELDS = {
    'orders': 'order_id customer_id order_status order_purchase_timestamp order_delivered_customer_date order_estimated_delivery_date',
    'customers': 'customer_id customer_unique_id customer_state',
    'order_reviews': 'review_id order_id review_score review_answer_timestamp',
    'order_items': 'order_id order_item_id product_id price',
    'products': 'product_id product_category_name',
}
KEYS = {'orders':['order_id'], 'customers':['customer_id'], 'order_items':['order_id','order_item_id'], 'products':['product_id']}


def load(db, path):
    counts = {}
    with zipfile.ZipFile(path) as source:
        for table, fields in FIELDS.items():
            name, = [s for s in source.namelist() if Path(s).name == f'olist_{table}_dataset.csv']
            with source.open(name) as stream:
                frame = pd.read_csv(stream, usecols=fields.split())
            if table in KEYS:
                k = KEYS[table]
                if frame.duplicated(k).any() or frame[k].isna().any().any():
                    raise ValueError(f'Invalid key in {table}')
            counts[table] = len(frame)
            frame.to_sql(table, db, index=False)
    db.executescript((ROOT/'orders.sql').read_text(encoding='utf8'))
    return counts


def delivery(frame):
    valid = frame.dropna(subset=['delay']).copy()
    valid['band'] = pd.cut(valid.delay, [-float('inf'),0,3,7,float('inf')],
                           labels=['准时或提前','迟 1–3 天','迟 4–7 天','迟 8 天以上'])
    valid['low'] = valid.score.le(2).astype(int)
    return valid.groupby('band', observed=False).agg(
        orders=('day','size'), rated=('score','count'), low=('low','sum')).reset_index()


def customers(frame):
    g = frame.groupby('buyer').agg(last=('day','max'), frequency=('day','size'), total=('cents','sum'))
    g['recency'] = (pd.Timestamp(frame.day.max())-pd.to_datetime(g['last'])).dt.days+1
    g['segment'] = '单次 · 常规'
    g.loc[g.total >= g.total.quantile(.8),'segment'] = '单次 · 高消费'
    g.loc[g.frequency >= 2,'segment'] = '复购 · 距今超 90 天'
    g.loc[(g.frequency >= 2)&(g.recency <= 90),'segment'] = '复购 · 近 90 天'
    return g


def cohorts(frame):
    first = frame.groupby('buyer').day.min()
    mature = first[pd.to_datetime(first) <= pd.Timestamp(frame.day.max())-pd.Timedelta(days=90)]
    days = (pd.to_datetime(frame.day)-pd.to_datetime(frame.buyer.map(mature))).dt.days
    repeated = frame.loc[days.between(1,90),'buyer'].unique()
    return mature.index.to_series().isin(repeated).groupby(mature.str[:7]).agg(['size','sum'])


def export(db, out, counts):
    f = pd.read_sql('SELECT * FROM facts ORDER BY day',db)
    n, cents = db.execute("""SELECT count(distinct o.order_id),sum(round(i.price*100))
        FROM orders o LEFT JOIN order_items i USING(order_id) WHERE order_status='delivered'""").fetchone()
    if len(f)!=n or f.cents.sum()!=cents or f[['buyer','day','cents']].isna().any().any():
        raise ValueError('Order reconciliation failed')
    f['amount'] = f.cents/100
    g = customers(f)
    monthly = f.groupby('month').agg(orders=('day','size'),gmv=('amount','sum'),buyers=('buyer','nunique'))
    monthly['aov'] = monthly.gmv/monthly.orders
    monthly['growth'] = monthly.gmv.pct_change(fill_method=None).where(
        monthly.index.to_series().astype('period[M]').astype(int).diff()==1)
    region = f.dropna(subset=['delay']).assign(late=lambda x:x.delay>0).groupby('region').agg(
        orders=('day','size'),late=('late','sum'),gmv=('amount','sum'))
    region['rate'] = region.late/region.orders
    products = pd.read_sql("""SELECT coalesce(product_category_name,'unknown') category,
       count(distinct order_id) orders, sum(round(price*100))/100.0 gmv
       FROM order_items JOIN facts USING(order_id) LEFT JOIN products USING(product_id)
       GROUP BY 1 ORDER BY 3 DESC,1""",db)
    products['share'] = products.gmv/products.gmv.sum()
    products['cumulative'] = products.share.cumsum()
    if round(products.gmv.sum()*100)!=cents:
        raise ValueError('Category reconciliation failed')
    segments = g.groupby('segment').agg(buyers=('total','size'), cents=('total','sum'),
                                         recency=('recency','median'),frequency=('frequency','mean'))
    segments['gmv'] = segments.pop('cents')/100
    observed = f.dropna(subset=["delay","score"]).copy()
    observed["low"] = observed.score.le(2)
    paired = observed.groupby(["region",observed.delay.gt(0)]).low.agg(["size","mean"]).unstack()
    paired.columns = ["on_n","late_n","on_rate","late_rate"]
    paired["gap"] = paired.late_rate-paired.on_rate
    tables_extra = dict(paired=paired.reset_index(),after=delivery(f[f.after_delivery==1]))
    tables = dict(**tables_extra,monthly=monthly.reset_index(), categories=products, regions=region.sort_values('late',ascending=False).reset_index(),
                  delivery=delivery(f), segments=segments.reset_index(), cohorts=cohorts(f).rename_axis('month').reset_index())
    summary = dict(start=f.day.min(),end=f.day.max(),orders=n,gmv=cents/100,buyers=len(g),
                   repeat=int((g.frequency>=2).sum()),missing=int(f.delay.isna().sum()),source=counts)
    out.mkdir(exist_ok=True,parents=True)
    for key, data in tables.items():
        data.to_csv(out/(key+'.csv'),index=False,encoding='utf-8-sig',float_format='%.6f')
        summary[key]=json.loads(data.to_json(orient='records'))
    report = json.dumps(summary,ensure_ascii=False,indent=2)
    (out/'results.json').write_text(report,encoding='utf8')
    html=(ROOT/'template.html').read_text(encoding='utf8').replace('__DATA__',report.replace('<',r'\u003c'))
    (out/'dashboard.html').write_text(html,encoding='utf8')
    print(n,'delivered orders;',len(g),'buyers;',out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--zip',type=Path)
    parser.add_argument('--out',type=Path,default=ROOT/'output')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, sqlite3.connect(':memory:') as db:
        path = args.zip or Path(tmp)/'source.zip'
        if not args.zip:
            urllib.request.urlretrieve(URL,path)
        export(db,args.out,load(db,path))
