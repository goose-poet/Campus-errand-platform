DAILY_METRICS_SQL = """
WITH RECURSIVE days(d) AS (
    SELECT date('now', '-' || (%s - 1) || ' days')
    UNION ALL
    SELECT date(d, '+1 day') FROM days WHERE d < date('now')
)
SELECT days.d AS date, COALESCE(m.total, 0) AS total, COALESCE(m.completed, 0) AS completed,
       COALESCE(m.cancelled, 0) AS cancelled, COALESCE(m.completion_rate, 0.0) AS completion_rate
FROM days
LEFT JOIN v_daily_metrics AS m ON m.d = days.d
ORDER BY days.d
"""

WALLET_RECONCILE_SQL = """
SELECT u.id, u.balance_cents,
       COALESCE(SUM(w.amount_cents), 0) AS ledger_net,
       u.balance_cents - COALESCE(SUM(w.amount_cents), 0) AS diff
FROM errand_user AS u
LEFT JOIN errand_wallettx AS w ON w.user_id = u.id
GROUP BY u.id, u.balance_cents
HAVING diff <> 0
ORDER BY u.id
"""

# External top-ups are outside the platform's transfers. Open escrow is held
# against the task rather than recorded as a credit to another user's wallet.
LEDGER_BALANCE_SQL = """
SELECT (
    SELECT COALESCE(SUM(amount_cents), 0)
    FROM errand_wallettx
    WHERE kind <> 'topup'
) + (
    SELECT COALESCE(SUM(reward_cents + est_cost_cents), 0)
    FROM errand_task
    WHERE status IN ('open', 'matched', 'purchasing', 'delivering', 'disputed')
) AS diff_cents
"""

STATUS_CONSISTENCY_SQL = """
SELECT t.id, t.status AS task_status, l.to_status AS last_log_status, t.runner_id
FROM errand_task AS t
LEFT JOIN errand_tasklog AS l ON l.id = (
    SELECT MAX(id) FROM errand_tasklog WHERE task_id = t.id
)
WHERE t.status IS NOT l.to_status
ORDER BY t.id
"""

RUNNER_RANK_SQL = """
WITH done AS (
    SELECT runner_id, COUNT(*) AS orders, SUM(reward_cents) AS income_cents
    FROM errand_task
    WHERE status = 'completed' AND runner_id IS NOT NULL
    GROUP BY runner_id
)
SELECT done.runner_id, u.username, done.orders, done.income_cents,
       ROUND(1.0 * u.rating_sum / NULLIF(u.rating_count, 0), 2) AS rating_avg,
       RANK() OVER (ORDER BY done.income_cents DESC) AS rank
FROM done
JOIN errand_user AS u ON u.id = done.runner_id
ORDER BY rank, done.runner_id
LIMIT %s
"""

CATEGORY_FULFILMENT_SQL = """
WITH tasks AS (
    SELECT category, status = 'completed' AS completed,
           status = 'completed' AND completed_at > deadline AS late,
           CASE WHEN status = 'completed' THEN
               (julianday(completed_at) - julianday(accepted_at)) * 1440
           END AS fulfilment_minutes
    FROM errand_task
    WHERE created_at >= date('now', '-' || (%s - 1) || ' days')
      AND created_at < date('now', '+1 day')
)
SELECT category, COUNT(*) AS total, SUM(completed) AS completed,
       ROUND(100.0 * SUM(completed) / COUNT(*), 2) AS completion_rate,
       COALESCE(SUM(late), 0) AS late,
       COALESCE(ROUND(100.0 * SUM(late) / NULLIF(SUM(completed), 0), 2), 0.0) AS late_rate,
       ROUND(AVG(fulfilment_minutes), 2) AS avg_fulfilment_minutes
FROM tasks
GROUP BY category
ORDER BY total DESC, category
"""


def _select(sql, params=()):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def daily_metrics(days=30):
    """Return the latest `days` UTC dates, including zero-order dates."""
    if type(days) is not int or days < 1:
        raise ValueError("days must be a positive integer")
    return _select(DAILY_METRICS_SQL, (days,))


def wallet_reconcile():
    """Return accounts whose spendable balances differ from their net ledger."""
    return _select(WALLET_RECONCILE_SQL)


def ledger_balance():
    """Return the difference in cents after accounting for top-ups and escrow."""
    return _select(LEDGER_BALANCE_SQL)[0]["diff_cents"]


def runner_rank(limit=10):
    """Rank runners by gross rewards from completed orders, before commission."""
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer")
    return _select(RUNNER_RANK_SQL, (limit,))


def category_fulfilment(days=30):
    """Group by creation date window and measure lateness among completed orders."""
    if type(days) is not int or days < 1:
        raise ValueError("days must be a positive integer")
    return _select(CATEGORY_FULFILMENT_SQL, (days,))


def admin_metrics(days):
    """Daily KPIs refer to the latest nonempty UTC creation date in the window."""
    from django.db.models import F, Sum
    from errand.models import Task, TxKind, WalletTx

    from datetime import date as _date, timedelta as _timedelta

    daily = daily_metrics(days)
    latest = next((row for row in reversed(daily) if row['total']), daily[-1])

    # 完成率 / 逾期率 / GMV 看“近 N 天窗口”，否则窗口最后一天没有完成单时会全为 0。
    window_start = _date.fromisoformat(latest['date']) - _timedelta(days=days - 1)
    window = Task.objects.filter(created_at__date__gte=window_start)
    completed_qs = window.filter(status='completed')
    window_tasks = window.count()
    completed = completed_qs.count()
    late = completed_qs.filter(completed_at__gt=F('deadline')).count()
    amounts = dict(WalletTx.objects.filter(task__in=completed_qs, kind__in=(
        TxKind.ESCROW_RELEASE_IN, TxKind.COMMISSION
    )).values_list('kind').annotate(amount=Sum('amount_cents')).order_by())
    return {
        # 累计单量是全库总数；今日单量取窗口内最后一个非空日期。
        'total_tasks': Task.objects.count(),
        'today_tasks': latest['total'],
        'kpi_date': latest['date'],
        'window_days': days,
        'window_tasks': window_tasks,
        'completion_rate': round(100 * completed / window_tasks, 2) if window_tasks else 0.0,
        'late_rate': round(100 * late / completed, 2) if completed else 0.0,
        'gmv_cents': sum(amounts.values()), 'commission_cents': amounts.get(TxKind.COMMISSION, 0),
        'daily': daily, 'categories': category_fulfilment(days), 'runner_rank': runner_rank(),
    }
