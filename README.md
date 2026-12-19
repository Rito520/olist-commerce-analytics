# Olist Commerce Analytics

**配送迟到与低分评价有什么关系？** 基于巴西电商平台 Olist 的历史订单，比较配送时效、评价时间与地区之间的差异，并从成交额、买家和品类三个角度检查经营结构。

下载 [dashboard.html](dashboard.html) 后用浏览器打开，四个视图均可离线使用。GitHub 文件预览仅展示源代码。阅读 [经营分析简报](findings.md) 了解样本选择及其对结论的影响。

## 数据与工具

[Olist 官方公开数据](https://github.com/olist/work-at-olist-data/tree/d9e49802f3e92d09ee94ab9ccc5e457f207a8959/datasets) · [来源仓库许可](https://github.com/olist/work-at-olist-data/blob/d9e49802f3e92d09ee94ab9ccc5e457f207a8959/LICENSE) · Copyright (c) 2019 @olist

Python 3.11、pandas 2.2、SQLite、原生 JavaScript。使用订单、商品明细、买家、商品和评价五张表。仅在看板中保存汇总值，不分发原始数据。

## 复现

```sh
python -m pip install -r requirements.txt
python analysis.py
python -m unittest -v
```

默认下载固定提交的 ZIP。已有官方仓库压缩包时可运行 `python analysis.py --zip source.zip`。输出在 `output/`，包含 dashboard.html、results.json 和八张汇总 CSV。根目录看板为固定快照，重建后可与之对照。可选用 Node.js 18+ 运行 `node validate.js` 检查快照的视图逻辑。

## 数据模型

- orders.sql 先按订单汇总商品金额，再按评价回复时间降序取每单最后一次有效评分。按商品行四舍五入到分后求和。下单日期决定归属月份。
- analysis.py 检查主键和关联前后订单数，并用明细、品类和订单三个口径核对金额。缺失配送日期的订单只退出时效分析。
- 复购使用跨订单的 customer_unique_id。观察窗口内至少两单即为复购，90 天复购另要求首购后第 1–90 天有新订单，并排除观察期不足的买家。
- 同期群的首购指数据中首次观察到的购买。数据首尾月份不完整，历史交易不能代表当前市场。
