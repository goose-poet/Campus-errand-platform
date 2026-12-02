"""[A14] Read-only query functions for the board and "my tasks" screens (Q1-Q3, Q6).

These are the only places in the project that build SQL by hand. Everything here
returns plain JSON-ready dicts rather than model instances, because these screens
need projections the ORM expresses poorly:

    Q1 board_page            runs on the v_task_board view (A10), which already
                             computes pending_bids and minutes_left in SQL
    Q2 recommend_for_runner  needs NOT EXISTS plus julianday() date arithmetic
    Q3 my_tasks              ordinary ORM filters, kept here so callers have one
                             import for every list projection
    Q6 status_consistency    "last log equals task.status" self-check for reports

Rules for the hand-written parts: every value is a bound parameter, and the only
string interpolated into SQL is the sort order, which comes from a whitelist - no
user input ever reaches the SQL text.

Timestamps are stored as UTC text; they are parsed back into aware datetimes so
DRF renders ISO-8601 and the SPA never has to guess a timezone.

中文：这里放广场与"我的订单"的只读查询（Q1–Q3、Q6），也是全项目仅有的手写 SQL 的地方。
四个函数统一返回可直接 JSON 化的 dict 而不是模型实例——这几屏要的投影 ORM 表达不干净：
Q1 直接跑在 A10 的 `v_task_board` 视图上（pending_bids 与 minutes_left 已在 SQL 里算好）；
Q2 需要 NOT EXISTS 加 julianday 日期运算；Q3 只是普通过滤，放在这里让调用方只需一个 import；
Q6 是报表用的"最后一条日志是否等于 task.status"自检。
手写部分的规矩：所有值都用绑定参数，唯一拼进 SQL 的是排序且必须落在白名单里——用户输入
永远不进 SQL 文本。时间在库里是 UTC 文本，这里解析回带时区的 datetime，交给 DRF 渲染成
ISO-8601，前端不必猜时区。
"""

from datetime import datetime, timezone as dt_timezone

from django.db import connection
from django.db.models import Count, Q

from errand.models import Category, Task, TaskStatus, Urgency
from errand.selectors.metrics import STATUS_CONSISTENCY_SQL

# Whitelisted sort orders: the only strings that get interpolated into SQL.
# 中文：排序白名单——唯一允许拼进 SQL 的字符串。
SORTS = {
    'latest': 'created_at DESC, id DESC',
    'reward': 'reward_cents DESC, created_at DESC, id DESC',
    'deadline': 'deadline ASC, created_at DESC, id DESC',
    'value': 'value_score DESC, created_at DESC, id DESC',
}

VALID_CATEGORIES = set(Category.values)
VALID_STATUSES = set(TaskStatus.values)
VALID_URGENCIES = set(Urgency.values)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50


def value_score_sql(prefix: str = '') -> str:
    """Reward per remaining hour, floored at 30 minutes.

    The floor keeps a nearly-expired order from producing an infinite score. The
    expression is duplicated in board_page and recommend_for_runner on purpose:
    the board reads the view's bare column names, the feed reads a joined table,
    so one needs ``t.`` prefixes and the other must not have them.

    中文：每小时悬赏额，剩余时间下限取 30 分钟，避免临期订单算出无限大。这个表达式在
    board_page 与 recommend_for_runner 里各写一次是有意的：广场查视图用裸列名，推荐流查
    联表要加 `t.` 前缀，两者不能共用同一段字符串。
    """
    p = prefix
    return (
        'ROUND({p}reward_cents / 100.0 '
        '/ max((julianday({p}deadline) - julianday(\'now\')) * 24.0, 0.5), 3)'.format(p=p)
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _parse_utc(value):
    """Turn stored UTC text into an aware datetime (or None)."""
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=dt_timezone.utc)
    text = str(value).replace('T', ' ').split('.')[0]
    return datetime.strptime(text, '%Y-%m-%d %H:%M:%S').replace(tzinfo=dt_timezone.utc)


def _escape_like(text: str) -> str:
    """Escape LIKE wildcards so a user typing % cannot widen the search."""
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def _minutes_left(deadline, now=None):
    """Remaining minutes, negative when overdue (same unit as v_task_board)."""
    if deadline is None:
        return None
    now = now or datetime.now(dt_timezone.utc)
    return int(round((deadline - now).total_seconds() / 60))


def _clamp_page(page, page_size):
    """Coerce pagination input into the contract's bounds (1..50 per page)."""
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(page_size)
    except (TypeError, ValueError):
        page_size = DEFAULT_PAGE_SIZE
    page_size = min(max(1, page_size), MAX_PAGE_SIZE)
    return page, page_size


def _envelope(count, page, page_size):
    """The list envelope every endpoint returns."""
    return {'count': count, 'page': page, 'page_size': page_size, 'results': []}


def _status_list(value):
    """Accept 'open' or 'open,matched'; unknown values are dropped, not fatal."""
    if not value:
        return ['open']
    if isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        items = str(value).split(',')
    picked = [s for s in (item.strip() for item in items) if s in VALID_STATUSES]
    return picked or ['open']


# ---------------------------------------------------------------------------
# [A14] Q1 - board page (runs on v_task_board)
# ---------------------------------------------------------------------------
def board_page(filters: dict | None = None, viewer=None) -> dict:
    """Paginated board listing for F08.

    ``viewer`` is accepted for symmetry with the other selectors and for future
    personalisation; the board itself looks the same to every signed-in user.

    The deadline filter is applied only when the caller asks for open orders, so
    the same view can serve "my tasks" style queries without it.
    中文：F08 的广场分页。`viewer` 参数为与其他 selector 保持一致、并留给后续个性化使用，
    广场对所有登录用户都一样。仅当调用方要 open 单时才加 deadline 过滤，"我的订单"复用同一
    视图时不会加。
    """
    filters = filters or {}
    page, page_size = _clamp_page(
        filters.get('page', 1), filters.get('page_size', DEFAULT_PAGE_SIZE)
    )
    statuses = _status_list(filters.get('status'))
    sort_sql = SORTS.get(str(filters.get('sort', 'latest')).lower(), SORTS['latest'])

    # A single status is written as `status = ?` rather than `status IN (?)`.
    # SQLite will not match a partial index - idx_task_open_board is defined with
    # `WHERE status='open'` - when the column is compared with IN, even with one
    # value in the list. Measured: with a category filter this single change moves
    # the plan from "idx_task_feed + temp b-tree for ORDER BY" to
    # "COVERING INDEX idx_task_open_board (category=? AND deadline>?)".
    # 中文：只有一个状态值时写成 `status = ?` 而不是 `status IN (?)`。SQLite 在列上用 IN
    # 比较时不会去匹配部分索引——而 idx_task_open_board 的定义就是 `WHERE status='open'`，
    # 哪怕列表里只有一个值也不行。实测：带分类过滤时，这一处改动把执行计划从
    # "idx_task_feed + 临时 B 树排序" 变成 "COVERING INDEX idx_task_open_board
    # (category=? AND deadline>?)"。
    if len(statuses) == 1:
        where = ['status = %s']
        params: list = [statuses[0]]
    else:
        where = ['status IN (%s)' % ','.join(['%s'] * len(statuses))]
        params = list(statuses)

    if statuses == ['open']:
        where.append("deadline > datetime('now')")
    elif 'open' in statuses:
        where.append("(status <> 'open' OR deadline > datetime('now'))")

    category = filters.get('category')
    if category:
        if category not in VALID_CATEGORIES:
            return _envelope(0, page, page_size)
        where.append('category = %s')
        params.append(category)

    urgency = filters.get('urgency')
    if urgency:
        if urgency not in VALID_URGENCIES:
            return _envelope(0, page, page_size)
        where.append('urgency = %s')
        params.append(urgency)

    keyword = (filters.get('q') or '').strip()
    if keyword:
        where.append("title LIKE %s ESCAPE '\\'")
        params.append('%' + _escape_like(keyword) + '%')

    where_sql = ' AND '.join(where)

    with connection.cursor() as cur:
        cur.execute('SELECT COUNT(*) FROM v_task_board WHERE ' + where_sql, params)
        count = cur.fetchone()[0]
        offset = (page - 1) * page_size
        if offset >= count:
            return _envelope(count, page, page_size)

        cur.execute(
            'SELECT id, title, category, status, reward_cents, est_cost_cents, '
            '       deadline, urgency, created_at, requester_id, requester_name, '
            '       requester_credit, pending_bids, minutes_left, ' +
            value_score_sql() + ' AS value_score '
            'FROM v_task_board WHERE ' + where_sql +
            ' ORDER BY ' + sort_sql +
            ' LIMIT %s OFFSET %s',
            params + [page_size, offset],
        )
        columns = [c[0] for c in cur.description]
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]

    envelope = _envelope(count, page, page_size)
    envelope['results'] = [_shape_board_row(r) for r in rows]
    return envelope


def _shape_board_row(row):
    """Map a v_task_board row onto the TaskSummary contract."""
    return {
        'id': row['id'],
        'title': row['title'],
        'category': row['category'],
        'status': row['status'],
        'reward_cents': row['reward_cents'],
        'est_cost_cents': row['est_cost_cents'],
        'deadline': _parse_utc(row['deadline']),
        'urgency': row['urgency'],
        'created_at': _parse_utc(row['created_at']),
        'requester_id': row['requester_id'],
        'requester_name': row['requester_name'],
        'requester_credit': row['requester_credit'],
        'pending_bids': row['pending_bids'],
        'minutes_left': row['minutes_left'],
    }


# ---------------------------------------------------------------------------
# [A14] Q2 - runner recommendation feed
# ---------------------------------------------------------------------------
def recommend_for_runner(runner, limit: int = 20) -> list:
    """Open orders the runner has not bid on, best value first.

    Excludes the runner's own orders and anything already bid on, then ranks by
    reward per remaining hour. ``limit`` is clamped to 1..50.

    中文：给跑腿员推荐可接单——排除自己发布的、自己已投标的，再按"每小时悬赏"排序，
    `limit` 收敛在 1–50。
    """
    try:
        limit = min(max(1, int(limit)), MAX_PAGE_SIZE)
    except (TypeError, ValueError):
        limit = DEFAULT_PAGE_SIZE

    sql = (
        'SELECT t.id, t.title, t.category, t.reward_cents, t.est_cost_cents, '
        '       t.deadline, t.urgency, t.created_at, t.requester_id, '
        '       u.username AS requester_name, ' +
        value_score_sql('t.') + ' AS value_score '
        'FROM errand_task t '
        'JOIN errand_user u ON u.id = t.requester_id '
        "WHERE t.status = 'open' "
        "  AND t.deadline > datetime('now') "
        '  AND t.requester_id <> %s '
        '  AND NOT EXISTS (SELECT 1 FROM errand_bid b '
        '                  WHERE b.task_id = t.id AND b.runner_id = %s) '
        'ORDER BY value_score DESC, t.created_at DESC '
        'LIMIT %s'
    )
    with connection.cursor() as cur:
        cur.execute(sql, [runner.pk, runner.pk, limit])
        columns = [c[0] for c in cur.description]
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]

    now = datetime.now(dt_timezone.utc)
    results = []
    for row in rows:
        deadline = _parse_utc(row['deadline'])
        results.append({
            'id': row['id'],
            'title': row['title'],
            'category': row['category'],
            'reward_cents': row['reward_cents'],
            'est_cost_cents': row['est_cost_cents'],
            'deadline': deadline,
            'urgency': row['urgency'],
            'created_at': _parse_utc(row['created_at']),
            'requester_id': row['requester_id'],
            'requester_name': row['requester_name'],
            'minutes_left': _minutes_left(deadline, now),
            'value_score': row['value_score'],
        })
    return results


# ---------------------------------------------------------------------------
# [A14] Q3 - my tasks (requester view / runner view)
# ---------------------------------------------------------------------------
def my_tasks(viewer, role: str = 'requester', statuses=None,
             page=1, page_size=DEFAULT_PAGE_SIZE) -> dict:
    """Tasks the viewer published or accepted, newest first (F12).

    ``role`` must be 'requester' or 'runner'; anything else is treated as
    'requester' because the argument is a UI tab, not a permission boundary.

    中文：F12 的"我的订单"，按发布者或接单者过滤，最新在前。`role` 只接受
    requester/runner，其他值按 requester 处理——这个参数是界面 Tab，不是权限边界。
    """
    page, page_size = _clamp_page(page, page_size)
    if role not in ('requester', 'runner'):
        role = 'requester'

    qs = Task.objects.select_related('requester').order_by('-created_at', '-id')
    qs = qs.filter(requester=viewer) if role == 'requester' else qs.filter(runner=viewer)

    picked = [s for s in (statuses or []) if s in VALID_STATUSES]
    if picked:
        qs = qs.filter(status__in=picked)

    qs = qs.annotate(pending_bids=Count('bids', filter=Q(bids__status='pending')))

    total = qs.count()
    offset = (page - 1) * page_size
    if offset >= total:
        return _envelope(total, page, page_size)
    window = qs[offset:offset + page_size]

    now = datetime.now(dt_timezone.utc)
    envelope = _envelope(total, page, page_size)
    envelope['results'] = [
        {
            'id': t.id,
            'title': t.title,
            'category': t.category,
            'status': t.status,
            'reward_cents': t.reward_cents,
            'est_cost_cents': t.est_cost_cents,
            'deadline': t.deadline,
            'urgency': t.urgency,
            'created_at': t.created_at,
            'requester_id': t.requester_id,
            'requester_name': t.requester.username,
            'pending_bids': t.pending_bids,
            'minutes_left': _minutes_left(t.deadline, now),
        }
        for t in window
    ]
    return envelope


# ---------------------------------------------------------------------------
# [A14] Q6 - status consistency (report / integrity check)
# ---------------------------------------------------------------------------
def status_consistency(limit: int = 100) -> list:
    """Orders whose status disagrees with their newest task log (Q6).

    An empty list is the healthy result. A row appearing here means some code
    path changed errand_task.status without writing the matching log - exactly
    the bug the log table exists to catch.

    The correlated MAX(id) probe is served by idx_log_task(task_id, id), so this
    stays cheap even with thousands of log rows.

    中文：找出"主表状态与最后一条日志不一致"的订单（Q6）。返回空列表才正常；出现行说明
    某处改了 `errand_task.status` 却没写日志——这正是日志表存在的意义。相关子查询的
    MAX(id) 由 idx_log_task(task_id, id) 承担，即使日志上万行也很便宜。
    """
    with connection.cursor() as cur:
        cur.execute(STATUS_CONSISTENCY_SQL + ' LIMIT %s', [max(1, int(limit))])
        return [
            {
                'task_id': row[0],
                'task_status': row[1],
                'last_log_status': row[2],
                'runner_id': row[3],
            }
            for row in cur.fetchall()
        ]
