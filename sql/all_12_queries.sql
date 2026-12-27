-- SQLite. Load tables orders, stores, experiment_assignment, cost_rider_by_hour from the raw CSVs (see src/analysis.py).
-- Constants from cost_sheet.json: margin 0.22, packaging 7, store-night 2300.
DROP TABLE IF EXISTS d;
CREATE TABLE d AS
WITH n AS (
 SELECT *, CASE WHEN created_at LIKE '%Z' THEN datetime(replace(replace(created_at,'T',' '),'Z',''),'+330 minutes') ELSE created_at END AS ist,
  CASE lower(trim(city)) WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru' WHEN 'bengaluru' THEN 'Bengaluru'
   WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai' WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
   ELSE 'Hyderabad' END AS city_clean,
  ROW_NUMBER() OVER (PARTITION BY order_id,status ORDER BY created_at) AS rn
 FROM orders),
u AS (SELECT * FROM n WHERE rn=1 AND upper(is_test) IN ('FALSE','0')),
r AS (SELECT replace(order_id,'-R','') AS order_id, -SUM(gmv) AS refund FROM u WHERE status='REFUNDED' GROUP BY 1)
SELECT u.order_id,u.customer_id,u.store_id,u.city_clean AS city,u.ist,u.gmv,u.discount,u.delivery_fee,
 u.promised_minutes,u.delivered_minutes,COALESCE(r.refund,0) AS refund,
 CAST(strftime('%H',u.ist) AS INT) AS hr, CAST(strftime('%H',u.ist) AS INT)<4 AS night, u.ist>='2026-09-28' AS since
FROM u LEFT JOIN r ON r.order_id=u.order_id WHERE u.status='DELIVERED';

-- Q1
SELECT COUNT(*) AS delivered_orders FROM d;

-- Q2
SELECT city, ROUND(SUM(gmv-refund),2) AS net_gmv FROM d WHERE since GROUP BY city ORDER BY net_gmv DESC;

-- Q3
SELECT ROUND(100.0*SUM(night)/COUNT(*),2) AS night_share_pct FROM d WHERE since;

-- Q4
SELECT night, ROUND(AVG(gmv),2) AS aov FROM d WHERE since GROUP BY night ORDER BY night DESC;

-- Q5
SELECT night, ROUND(100.0*AVG(delivered_minutes<=promised_minutes),2) AS on_time_pct FROM d WHERE since GROUP BY night ORDER BY night DESC;

-- Q6
WITH p AS (SELECT COUNT(*)*MAX(COUNT_N)*2300.0 AS store_pool FROM stores, (SELECT COUNT(DISTINCT date(ist)) AS COUNT_N FROM d WHERE night AND since) WHERE upper(night_enabled) IN ('TRUE','1')),
x AS (SELECT night, COUNT(*) AS n, SUM(0.22*(gmv-discount-refund)+delivery_fee-c.rider_cost_per_order-7) AS v
 FROM d JOIN cost_rider_by_hour c ON c.hour=d.hr WHERE since GROUP BY night)
SELECT night, ROUND((v-CASE WHEN night THEN store_pool ELSE 0 END)/n,2) AS cm_per_order FROM x,p ORDER BY night DESC;

-- Q7
WITH s AS (SELECT city, COUNT(*)*(SELECT COUNT(DISTINCT date(ist)) FROM d WHERE night AND since)*2300.0 AS cost FROM stores WHERE upper(night_enabled) IN ('TRUE','1') GROUP BY city),
x AS (SELECT city, COUNT(*) AS n, SUM(0.22*(gmv-discount-refund)+delivery_fee-c.rider_cost_per_order-7) AS v FROM d JOIN cost_rider_by_hour c ON c.hour=d.hr WHERE since AND night GROUP BY city)
SELECT x.city, ROUND((v-cost)/n,2) AS night_cm_per_order FROM x JOIN s USING(city) ORDER BY 2;

-- Q8
SELECT ROUND(100.0*AVG(k>=2),2) AS night_repeat_pct FROM (SELECT customer_id, COUNT(*) AS k FROM d WHERE night AND since GROUP BY customer_id);

-- Q9
SELECT night, ROUND(100.0*SUM(refund)/SUM(gmv),2) AS refund_rate_pct FROM d WHERE since GROUP BY night ORDER BY night DESC;

-- Q10
SELECT COUNT(*)-(SELECT COUNT(*) FROM (SELECT DISTINCT order_id,status FROM orders)) AS duplicate_rows FROM orders;

-- Q11
SELECT COUNT(*) AS utc_rows FROM orders WHERE created_at LIKE '%Z';

-- Q12
WITH a AS (SELECT experiment_group AS g, COUNT(*) AS users FROM experiment_assignment GROUP BY 1),
o AS (SELECT e.experiment_group AS g, COUNT(*) AS n FROM d JOIN experiment_assignment e USING(customer_id) WHERE night AND since GROUP BY 1),
x AS (SELECT g, 1.0*n/users AS per_user FROM a JOIN o USING(g))
SELECT g, ROUND(per_user,4) AS night_orders_per_user, ROUND(100*(per_user/(SELECT per_user FROM x WHERE g='control')-1),2) AS lift_pct FROM x;
