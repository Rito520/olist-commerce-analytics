import json
import sqlite3
import unittest

import pandas as pd

from analysis import ROOT, cohorts, customers, delivery


class Checks(unittest.TestCase):
    def test_boundaries(self):
        sample = pd.DataFrame({'delay': [0,1,3,4,7,8,None], 'score':[2,3,None,1,5,2,1], 'day':['x']*7})
        result = delivery(sample)
        self.assertEqual(list(result.orders),[1,2,2,1])
        self.assertEqual(list(result.low),[1,0,1,1])
        self.assertEqual(result.rated.sum(),5)

    def test_followup(self):
        data = pd.DataFrame({'buyer':['A','A','B','B','C'],'day':['2021-01-01','2021-04-01','2021-01-01','2021-01-01','2021-03-01']})
        self.assertEqual(cohorts(data).values.tolist(),[[2,1]])

    def test_customer_key(self):
        data = pd.DataFrame({'buyer':['A','A','B'],'day':['2021-01-01']*3,'cents':[10,20,40]})
        self.assertEqual(customers(data).loc['A','total'],30)

    def test_join_multiplicity(self):
        with sqlite3.connect(':memory:') as db:
            db.executescript("""
            CREATE TABLE orders AS SELECT 'a' order_id,'c' customer_id,'delivered' order_status,
            '2020-01-01' order_purchase_timestamp,'2020-01-02 17:00' order_delivered_customer_date,
            '2020-01-02' order_estimated_delivery_date;
            CREATE TABLE customers AS SELECT 'c' customer_id,'b' customer_unique_id,'SP' customer_state;
            CREATE TABLE order_items AS SELECT 'a' order_id,1.01 price UNION ALL SELECT 'a',2.02;
            CREATE TABLE order_reviews AS SELECT 'a' order_id,1 review_id,2 review_score,'2020-01-01' review_answer_timestamp
            UNION ALL SELECT 'a',2,4,'2020-01-03';
            """)
            db.executescript((ROOT/'orders.sql').read_text(encoding='utf8'))
            self.assertEqual(db.execute('select cents,score,delay,after_delivery from facts').fetchall(),[(303,4,0,1)])

    def test_snapshot(self):
        data=json.loads((ROOT/'dashboard.html').read_text(encoding='utf8').split('const d=',1)[1].split(';',1)[0])
        self.assertEqual(data['orders'],96478)
        self.assertEqual(sum(x['orders'] for x in data['delivery'])+data['missing'],data['orders'])
        for key in ('monthly','categories','segments'):
            self.assertAlmostEqual(sum(x['gmv'] for x in data[key]),data['gmv'],places=2)
        self.assertEqual(sum(x['buyers'] for x in data['segments']),data['buyers'])
