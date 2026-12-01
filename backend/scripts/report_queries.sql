-- R01 Daily orders and completion rate, grouped by UTC creation date.
SELECT d, total, completed, cancelled, completion_rate
FROM v_daily_metrics
ORDER BY d;

-- R02 Average order value uses the published reward plus estimated cost.
SELECT category, COUNT(*) AS total,
       ROUND(AVG(reward_cents + est_cost_cents), 2) AS avg_order_value_cents
FROM errand_task
GROUP BY category
ORDER BY total DESC, category;

-- R03 Order creation heatmap. In UTC, Sunday is weekday 0.
SELECT CAST(strftime('%w', created_at) AS INTEGER) AS weekday,
       CAST(strftime('%H', created_at) AS INTEGER) AS hour,
       COUNT(*) AS total
FROM errand_task
GROUP BY weekday, hour
ORDER BY weekday, hour;

-- R04 Elapsed minutes from publication to acceptance, for accepted orders.
SELECT COUNT(*) AS accepted_orders,
       ROUND(AVG((julianday(accepted_at) - julianday(created_at)) * 1440), 2) AS avg_accept_minutes
FROM errand_task
WHERE accepted_at IS NOT NULL;

-- R05 Commission credited to the platform.
SELECT COALESCE(SUM(amount_cents), 0) AS commission_cents
FROM errand_wallettx
WHERE kind = 'commission';

-- R06 Escrow still held, measured from the net postings linked to each order.
WITH by_task AS (
    SELECT task_id, -SUM(amount_cents) AS escrow_cents
    FROM errand_wallettx
    WHERE task_id IS NOT NULL
    GROUP BY task_id
)
SELECT COUNT(*) AS unsettled_orders,
       COALESCE(SUM(escrow_cents), 0) AS escrow_cents
FROM by_task
WHERE escrow_cents > 0;

-- R07 Top ten accounts by available balance.
SELECT id, username, balance_cents
FROM errand_user
ORDER BY balance_cents DESC, id
LIMIT 10;

-- R08 Percentage of published orders with at least one posted refund.
WITH totals AS (
    SELECT COUNT(*) AS total_orders,
           COUNT(CASE WHEN EXISTS (
               SELECT 1 FROM errand_wallettx AS w
               WHERE w.task_id = t.id AND w.kind = 'refund'
           ) THEN 1 END) AS refunded_orders
    FROM errand_task AS t
)
SELECT total_orders, refunded_orders,
       COALESCE(ROUND(100.0 * refunded_orders / NULLIF(total_orders, 0), 2), 0.0) AS refund_rate
FROM totals;

-- R09 Nearest-rank percentiles of actual runner payouts, among paid runners.
WITH payouts AS (
    SELECT user_id, SUM(amount_cents) AS payout_cents
    FROM errand_wallettx
    WHERE kind = 'escrow_release_in'
    GROUP BY user_id
), ranked AS (
    SELECT payout_cents,
           ROW_NUMBER() OVER (ORDER BY payout_cents, user_id) AS position,
           COUNT(*) OVER () AS size
    FROM payouts
)
SELECT COUNT(*) AS paid_runners,
       MAX(CASE WHEN position = (size * 25 + 99) / 100 THEN payout_cents END) AS p25_payout_cents,
       MAX(CASE WHEN position = (size * 50 + 99) / 100 THEN payout_cents END) AS p50_payout_cents,
       MAX(CASE WHEN position = (size * 75 + 99) / 100 THEN payout_cents END) AS p75_payout_cents,
       MAX(CASE WHEN position = (size * 90 + 99) / 100 THEN payout_cents END) AS p90_payout_cents
FROM ranked;

-- R10 Number of submitted reviews at each rating.
SELECT rating, COUNT(*) AS reviews
FROM errand_review
GROUP BY rating
ORDER BY rating;

-- R11 Print-order page count before multiplying by number of copies.
SELECT print_pages, COUNT(*) AS orders
FROM errand_task
WHERE category = 'print' AND print_pages IS NOT NULL
GROUP BY print_pages
ORDER BY print_pages;

-- R12 Percentage of published orders with a dispute, including resolved ones.
WITH totals AS (
    SELECT COUNT(*) AS total_orders,
           COUNT(CASE WHEN EXISTS (
               SELECT 1 FROM errand_dispute AS d WHERE d.task_id = t.id
           ) THEN 1 END) AS disputed_orders
    FROM errand_task AS t
)
SELECT total_orders, disputed_orders,
       COALESCE(ROUND(100.0 * disputed_orders / NULLIF(total_orders, 0), 2), 0.0) AS dispute_rate
FROM totals;
