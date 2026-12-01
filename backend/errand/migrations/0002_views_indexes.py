"""[A12] Create the two read-only reporting views ([A10]).

Django has no concept of SQL views, so the objects from ``schema.sql`` are added
with ``RunSQL``. One statement per RunSQL on purpose: the sqlite3 driver refuses a
multi-statement script passed to a single ``cursor.execute()``.

    v_task_board      board listing: requester join, pending-bid count, minutes left
    v_daily_metrics   per-day totals plus completion and cancellation rates

Both views are read-only; nothing in the application writes through them.

中文：Django 没有"视图"这个概念，因此用 `RunSQL` 把 schema.sql 里的两个视图补上。
故意一条 SQL 一个 RunSQL —— sqlite3 驱动不允许一次 `cursor.execute()` 执行多语句脚本。
`v_task_board` 供广场列表（含下单人、待处理投标数、剩余分钟），`v_daily_metrics` 供仪表盘
折线（按日单量、完成数、取消数、完成率）。两个视图都是只读，应用不会通过它们写库。
"""

from django.db import migrations

CREATE_TASK_BOARD = """
CREATE VIEW v_task_board AS
SELECT t.id,
       t.title,
       t.category,
       t.status,
       t.reward_cents,
       t.est_cost_cents,
       t.deadline,
       t.urgency,
       t.created_at,
       t.requester_id,
       u.username      AS requester_name,
       u.credit_score  AS requester_credit,
       (SELECT COUNT(*)
          FROM errand_bid b
         WHERE b.task_id = t.id
           AND b.status = 'pending') AS pending_bids,
       CAST(ROUND((julianday(t.deadline) - julianday('now')) * 1440) AS INTEGER)
                                   AS minutes_left
FROM errand_task t
JOIN errand_user u ON u.id = t.requester_id;
"""

CREATE_DAILY_METRICS = """
CREATE VIEW v_daily_metrics AS
SELECT date(created_at)                                        AS d,
       COUNT(*)                                                AS total,
       SUM(status = 'completed')                               AS completed,
       SUM(status = 'cancelled')                               AS cancelled,
       ROUND(100.0 * SUM(status = 'completed') / COUNT(*), 2)  AS completion_rate
FROM errand_task
GROUP BY date(created_at);
"""


class Migration(migrations.Migration):
    """Add the views on top of the tables created by 0001_initial."""

    dependencies = [
        ('errand', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=CREATE_TASK_BOARD,
            reverse_sql='DROP VIEW IF EXISTS v_task_board;',
        ),
        migrations.RunSQL(
            sql=CREATE_DAILY_METRICS,
            reverse_sql='DROP VIEW IF EXISTS v_daily_metrics;',
        ),
    ]
