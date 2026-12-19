-- Grain: one delivered order. Never join two raw fact tables on order_id.
CREATE TABLE facts AS
WITH basket AS (
 SELECT order_id, SUM(CAST(ROUND(price*100) AS INTEGER)) cents
 FROM order_items GROUP BY order_id
), ranked AS (
 SELECT order_id, review_score, review_answer_timestamp, ROW_NUMBER() OVER (
  PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC, review_score DESC
 ) rn FROM order_reviews WHERE review_score BETWEEN 1 AND 5
)
SELECT o.order_id, c.customer_unique_id buyer, c.customer_state region,
 date(order_purchase_timestamp) day, substr(order_purchase_timestamp,1,7) month,
 date(order_delivered_customer_date) arrival, date(order_estimated_delivery_date) promise,
 CAST(julianday(date(order_delivered_customer_date))-julianday(date(order_estimated_delivery_date)) AS INTEGER) delay,
 b.cents, r.review_score score, r.review_answer_timestamp >= o.order_delivered_customer_date after_delivery
FROM orders o JOIN customers c USING(customer_id)
JOIN basket b USING(order_id) LEFT JOIN ranked r ON r.order_id=o.order_id AND r.rn=1
WHERE o.order_status='delivered';
CREATE UNIQUE INDEX order_key ON facts(order_id);
