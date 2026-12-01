"""[A11] Django models for the Campus Errand Platform.

This module mirrors ``backend/scripts/schema.sql`` table by table ([A01]-[A08]) so that
the ORM and the reference DDL describe the same database.

Where a rule lives
    * Django handles it well  -> ``Meta.constraints`` / ``Meta.indexes`` here, and
      Django emits the matching CHECK / INDEX / UNIQUE when it builds the schema.
    * Django cannot express it -> kept in ``schema.sql`` only, enforced by the
      standalone bootstrap and by serializers (listed at the bottom of this file).

Every model sets an explicit ``db_table`` so table names match the DDL and the
report without relying on Django's default naming.

中文：本模块与 `backend/scripts/schema.sql` 按 A1–A8 逐表对应，保证 ORM 与参考 DDL 描述
同一个数据库。规则归属：Django 能表达的（CHECK / INDEX / UNIQUE / 生成列）写在
`Meta.constraints` 与 `Meta.indexes`，由 Django 在建表时生成；Django 表达不了的（长度区间、
文本格式、跨表规则）只保留在 schema.sql 与序列化器里，文件末尾列出了这些差异。
所有模型都显式指定 `db_table`，避免依赖 Django 的默认命名。
"""

from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxLengthValidator, MinLengthValidator
from django.db import models
from django.db.models import F, Q


# ---------------------------------------------------------------------------
# Enumerations
#
# TextChoices instead of SQL ENUM: SQLite has no ENUM, so the column is TEXT and
# the allowed values are enforced by Django's choices plus a CHECK constraint.
#
# 中文：用 TextChoices 而不是数据库 ENUM —— SQLite 没有 ENUM，列类型是 TEXT，取值范围
# 由 Django 的 choices 与 CHECK 约束共同保证。
# ---------------------------------------------------------------------------
class Role(models.TextChoices):
    MEMBER = 'member', 'Member'
    ADMIN = 'admin', 'Admin'


class RunnerStatus(models.TextChoices):
    UNVERIFIED = 'unverified', 'Unverified'
    PENDING = 'pending', 'Pending'
    APPROVED = 'approved', 'Approved'
    SUSPENDED = 'suspended', 'Suspended'


class Category(models.TextChoices):
    FOOD = 'food', 'Food'
    MEDICINE = 'medicine', 'Medicine'
    PRINT = 'print', 'Print'
    DOCUMENT = 'document', 'Document'
    OTHER = 'other', 'Other'


class TaskStatus(models.TextChoices):
    OPEN = 'open', 'Open'
    MATCHED = 'matched', 'Matched'
    PURCHASING = 'purchasing', 'Purchasing'
    DELIVERING = 'delivering', 'Delivering'
    COMPLETED = 'completed', 'Completed'
    CANCELLED = 'cancelled', 'Cancelled'
    EXPIRED = 'expired', 'Expired'
    DISPUTED = 'disputed', 'Disputed'


class Urgency(models.TextChoices):
    NORMAL = 'normal', 'Normal'
    URGENT = 'urgent', 'Urgent'


class BidStatus(models.TextChoices):
    PENDING = 'pending', 'Pending'
    ACCEPTED = 'accepted', 'Accepted'
    REJECTED = 'rejected', 'Rejected'
    WITHDRAWN = 'withdrawn', 'Withdrawn'


class TxKind(models.TextChoices):
    TOPUP = 'topup', 'Top-up'
    ESCROW_FREEZE = 'escrow_freeze', 'Escrow freeze'
    ESCROW_RELEASE_IN = 'escrow_release_in', 'Escrow release in'
    COMMISSION = 'commission', 'Commission'
    REFUND = 'refund', 'Refund'
    ADJUST = 'adjust', 'Adjust'


class DisputeStatus(models.TextChoices):
    OPEN = 'open', 'Open'
    REVIEWING = 'reviewing', 'Reviewing'
    REFUNDED = 'refunded', 'Refunded'
    RELEASED = 'released', 'Released'
    REJECTED = 'rejected', 'Rejected'


class DisputeReason(models.TextChoices):
    NOT_DELIVERED = 'not_delivered', 'Not delivered'
    WRONG_ITEM = 'wrong_item', 'Wrong item'
    DAMAGED = 'damaged', 'Damaged'
    LATE = 'late', 'Late'
    OTHER = 'other', 'Other'


# States that are allowed to exist WITHOUT a runner; every other state must have
# one. The list is the complement of RUNNER_REQUIRED_STATUSES and mirrors the DDL
# wording in schema.sql (`status IN ('open','expired','cancelled','disputed') OR
# runner_id IS NOT NULL`).
NO_RUNNER_STATUSES = [
    TaskStatus.OPEN,
    TaskStatus.EXPIRED,
    TaskStatus.CANCELLED,
    TaskStatus.DISPUTED,
]
# Dispute states that are still unresolved.
DISPUTE_IN_FLIGHT = [DisputeStatus.OPEN, DisputeStatus.REVIEWING]


# ---------------------------------------------------------------------------
# [A01] - errand_user
#
# Inherits AbstractUser so password hashing, authenticate() and createsuperuser
# keep working. username is overridden to max_length=30 (decision A) so the model
# and the 3-30 CHECK in schema.sql agree; email becomes required and unique.
#
# 中文：继承 AbstractUser，复用密码哈希、authenticate() 与 createsuperuser。
# username 覆写为 max_length=30（既定方案 A），与 schema.sql 的 3–30 CHECK 对齐；
# email 改为必填且唯一。
# ---------------------------------------------------------------------------
class User(AbstractUser):
    username = models.CharField(
        max_length=30,
        unique=True,
        validators=[MinLengthValidator(3)],
        help_text='3-30 characters; must stay in sync with the DB CHECK.',
    )
    email = models.EmailField(unique=True)
    phone = models.CharField(
        max_length=20, unique=True, null=True, blank=True,
        validators=[MinLengthValidator(8)],
    )

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    runner_status = models.CharField(
        max_length=12, choices=RunnerStatus.choices, default=RunnerStatus.UNVERIFIED,
    )
    credit_score = models.PositiveSmallIntegerField(default=100)
    rating_sum = models.PositiveIntegerField(default=0)
    rating_count = models.PositiveIntegerField(default=0)
    completed_orders = models.PositiveIntegerField(default=0)
    balance_cents = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'errand_user'
        constraints = [
            # enum guards: Django does NOT emit a CHECK for `choices`, and both the
            # migrations and schema.sql build this table, so the allowed values are
            # declared explicitly to keep both build paths equally strict.
            models.CheckConstraint(
                condition=Q(role__in=Role.values), name='ck_user_role_valid',
            ),
            models.CheckConstraint(
                condition=Q(runner_status__in=RunnerStatus.values),
                name='ck_user_runner_status_valid',
            ),
            models.CheckConstraint(
                condition=Q(credit_score__lte=150),
                name='ck_user_credit_score_max',
            ),
            # every review is 1-5 stars, so count <= sum <= 5 * count
            models.CheckConstraint(
                condition=Q(rating_sum__gte=F('rating_count')),
                name='ck_user_rating_sum_min',
            ),
            models.CheckConstraint(
                condition=Q(rating_sum__lte=F('rating_count') * 5),
                name='ck_user_rating_sum_max',
            ),
        ]

    @property
    def rating_avg(self):
        """Average star rating, rounded to 2 decimals; 0 when unrated."""
        if not self.rating_count:
            return 0.0
        return round(self.rating_sum / self.rating_count, 2)

    @property
    def can_bid(self):
        """Runner gate: approved and credit score at least 60."""
        return (
            self.runner_status == RunnerStatus.APPROVED
            and self.credit_score >= 60
        )


# ---------------------------------------------------------------------------
# [A02] - errand_task (order header, current state only)
#
# Six cross-column CHECKs mirror schema.sql A2: accept timestamp pairing, runner
# required after matching, the print pages/price pair in both directions, and the
# two terminal-state timestamps.
# The legal status transitions are NOT here: they depend on history and actor, so
# they live in services/rules.py (S18 assert_transition).
#
# 中文：订单头表，只存当前状态。六条跨列 CHECK 与 schema.sql A2 一一对应：接单时间成对、
# 接单后必须有接单者、文印 pages/price 双向成对、以及两个终态各需时间戳。
# 状态迁移不在这里——它依赖历史与操作者，放在 services/rules.py 的 S18。
# ---------------------------------------------------------------------------
class Task(models.Model):
    requester = models.ForeignKey(
        User, on_delete=models.RESTRICT, related_name='requested_tasks',
        db_column='requester_id', db_index=False,
    )
    runner = models.ForeignKey(
        User, on_delete=models.RESTRICT, related_name='running_tasks',
        null=True, blank=True, db_column='runner_id', db_index=False,
    )

    title = models.CharField(max_length=120)
    description = models.TextField(null=True, blank=True)
    category = models.CharField(max_length=10, choices=Category.choices)

    pickup_location = models.CharField(max_length=120)
    dropoff_location = models.CharField(max_length=120)
    contact_phone = models.CharField(max_length=20, null=True, blank=True)

    reward_cents = models.PositiveIntegerField()
    est_cost_cents = models.PositiveIntegerField(default=0)
    deadline = models.DateTimeField()
    urgency = models.CharField(
        max_length=10, choices=Urgency.choices, default=Urgency.NORMAL,
    )
    status = models.CharField(
        max_length=12, choices=TaskStatus.choices, default=TaskStatus.OPEN,
    )

    # print options, meaningful only when category == 'print'
    print_pages = models.PositiveIntegerField(null=True, blank=True)
    print_copies = models.PositiveSmallIntegerField(default=1)
    print_color = models.CharField(
        max_length=5, choices=[('bw', 'Black and white'), ('color', 'Colour')],
        default='bw',
    )
    print_duplex = models.BooleanField(default=True)
    print_paper = models.CharField(
        max_length=2, choices=[('A4', 'A4'), ('A3', 'A3')], default='A4',
    )
    print_price_cents = models.PositiveIntegerField(null=True, blank=True)

    cancel_reason = models.CharField(max_length=200, null=True, blank=True)
    version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'errand_task'
        indexes = [
            models.Index(fields=['status', 'created_at'], name='idx_task_feed'),
            models.Index(
                fields=['category', 'deadline'],
                name='idx_task_open_board',
                condition=Q(status=TaskStatus.OPEN),
            ),
            models.Index(fields=['runner', 'status'], name='idx_task_runner'),
            models.Index(fields=['requester', 'created_at'], name='idx_task_requester'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(category__in=Category.values), name='ck_task_category_valid',
            ),
            models.CheckConstraint(
                condition=Q(status__in=TaskStatus.values), name='ck_task_status_valid',
            ),
            models.CheckConstraint(
                condition=Q(urgency__in=Urgency.values), name='ck_task_urgency_valid',
            ),
            models.CheckConstraint(
                condition=Q(print_color__in=['bw', 'color']),
                name='ck_task_print_color_valid',
            ),
            models.CheckConstraint(
                condition=Q(print_paper__in=['A4', 'A3']),
                name='ck_task_print_paper_valid',
            ),
            # no runner implies no accept timestamp
            models.CheckConstraint(
                condition=Q(runner__isnull=False) | Q(accepted_at__isnull=True),
                name='ck_task_accept_pair',
            ),
            # every state after matching must have a runner: expressed as
            # "state allows no runner" OR "runner present" - the same way the DDL
            # writes it. Inverting this list silently rejects every open order.
            models.CheckConstraint(
                condition=Q(status__in=NO_RUNNER_STATUSES) | Q(runner__isnull=False),
                name='ck_task_runner_required',
            ),
            # print orders carry pages + price; non-print orders carry neither
            models.CheckConstraint(
                condition=~Q(category=Category.PRINT)
                | (Q(print_pages__isnull=False) & Q(print_price_cents__isnull=False)),
                name='ck_task_print_required',
            ),
            models.CheckConstraint(
                condition=Q(category=Category.PRINT)
                | (Q(print_pages__isnull=True) & Q(print_price_cents__isnull=True)),
                name='ck_task_print_forbidden',
            ),
            # terminal states must carry their timestamp
            models.CheckConstraint(
                condition=~Q(status=TaskStatus.COMPLETED) | Q(completed_at__isnull=False),
                name='ck_task_completed_at',
            ),
            models.CheckConstraint(
                condition=~Q(status=TaskStatus.CANCELLED) | Q(cancelled_at__isnull=False),
                name='ck_task_cancelled_at',
            ),
        ]

    @property
    def escrow_cents(self):
        """Amount frozen when the order was created."""
        return self.reward_cents + self.est_cost_cents


# ---------------------------------------------------------------------------
# [A03] - errand_taskitem
#
# line_total_cents is a GeneratedField with db_persist=True (STORED), so the
# database computes it and the application cannot write an inconsistent total.
#
# 中文：明细行。`line_total_cents` 用 `GeneratedField(db_persist=True)` 生成 STORED
# 列，由数据库计算，应用层无法写入不一致的合计。
# ---------------------------------------------------------------------------
class TaskItem(models.Model):
    task = models.ForeignKey(
        Task, on_delete=models.CASCADE, related_name='items', db_column='task_id', db_index=False,
    )
    item_name = models.CharField(max_length=120)
    quantity = models.PositiveSmallIntegerField()
    unit_price_cents = models.PositiveIntegerField()
    note = models.CharField(max_length=200, null=True, blank=True)
    line_total_cents = models.GeneratedField(
        expression=F('quantity') * F('unit_price_cents'),
        output_field=models.BigIntegerField(),
        db_persist=True,
    )

    class Meta:
        db_table = 'errand_taskitem'
        indexes = [models.Index(fields=['task'], name='idx_item_task')]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1) & Q(quantity__lte=99),
                name='ck_item_quantity_range',
            ),
            models.CheckConstraint(
                condition=Q(unit_price_cents__lte=100000),
                name='ck_item_unit_price_max',
            ),
        ]


# ---------------------------------------------------------------------------
# [A04] - errand_bid
#
# UNIQUE(task, runner) stops double bidding; the conditional UniqueConstraint
# uq_bid_accepted is the database-level guarantee that one order has at most one
# accepted bid, i.e. the last line of defence behind S06's conditional UPDATE.
# "Cannot bid on your own order" and "fee <= reward" need other rows, so they are
# enforced in S05 (can_bid + validation).
#
# 中文：投标表。`UNIQUE(task, runner)` 防止重复投标；条件唯一约束 `uq_bid_accepted`
# 在数据库层保证"一单最多一个 accepted"，是 S06 条件更新之后的最后防线。
# "不能投自己的单"与"报价不得高于悬赏"需要读其他行，交给 S05 的 can_bid 与入参校验。
# ---------------------------------------------------------------------------
class Bid(models.Model):
    task = models.ForeignKey(
        Task, on_delete=models.CASCADE, related_name='bids', db_column='task_id', db_index=False,
    )
    runner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='bids', db_column='runner_id', db_index=False,
    )
    quoted_fee_cents = models.PositiveIntegerField(null=True, blank=True)
    eta_minutes = models.PositiveSmallIntegerField()
    message = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=BidStatus.choices, default=BidStatus.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'errand_bid'
        indexes = [
            models.Index(fields=['task', 'status'], name='idx_bid_task_status'),
            models.Index(fields=['runner', 'created_at'], name='idx_bid_runner'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=BidStatus.values), name='ck_bid_status_valid',
            ),
            models.UniqueConstraint(
                fields=['task', 'runner'], name='uq_bid_task_runner',
            ),
            models.UniqueConstraint(
                fields=['task'],
                condition=Q(status=BidStatus.ACCEPTED),
                name='uq_bid_accepted',
            ),
            models.CheckConstraint(
                condition=Q(eta_minutes__gte=1) & Q(eta_minutes__lte=600),
                name='ck_bid_eta_range',
            ),
            models.CheckConstraint(
                condition=Q(quoted_fee_cents__isnull=True)
                | Q(quoted_fee_cents__lte=50000),
                name='ck_bid_quoted_fee_max',
            ),
        ]


# ---------------------------------------------------------------------------
# [A05] - errand_tasklog (append-only event log)
#
# The service layer only inserts here; nothing updates or deletes a row, which is
# what makes the log trustworthy as an audit trail and as the source of Q6's
# "last log equals task.status" check. A no-op transition is rejected.
#
# 中文：只追加的事件日志，服务层只插入、不更新不删除，因此可信；也是 Q6 "最后一条日志
# 等于 task.status" 校验的数据来源。禁止 from_status == to_status 的空迁移。
# ---------------------------------------------------------------------------
class TaskLog(models.Model):
    task = models.ForeignKey(
        Task, on_delete=models.CASCADE, related_name='logs', db_column='task_id', db_index=False,
    )
    actor = models.ForeignKey(
        User, on_delete=models.SET_NULL, related_name='task_logs',
        null=True, blank=True, db_column='actor_id', db_index=False,
    )
    from_status = models.CharField(
        max_length=12, choices=TaskStatus.choices, null=True, blank=True,
    )
    to_status = models.CharField(max_length=12, choices=TaskStatus.choices)
    note = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'errand_tasklog'
        indexes = [models.Index(fields=['task', 'id'], name='idx_log_task')]
        constraints = [
            models.CheckConstraint(
                condition=Q(to_status__in=TaskStatus.values),
                name='ck_log_to_status_valid',
            ),
            models.CheckConstraint(
                condition=Q(from_status__isnull=True)
                | Q(from_status__in=TaskStatus.values),
                name='ck_log_from_status_valid',
            ),
            models.CheckConstraint(
                condition=Q(from_status__isnull=True)
                | ~Q(from_status=F('to_status')),
                name='ck_log_real_transition',
            ),
        ]
        ordering = ['id']


# ---------------------------------------------------------------------------
# [A06] - errand_wallettx (signed append-only ledger)
#
# amount_cents is signed, so it must stay an IntegerField (not positive). The
# sign/kind agreement check is the most valuable one here: a refund stored as a
# debit would silently break both the per-user reconcile (Q5) and the
# flow-conservation check (Q5b, kinds other than topup/adjust must net to zero).
#
# 中文：有符号的资金流水。`amount_cents` 可为负，因此用 IntegerField 而不是 positive 字段。
# 最有价值的是"符号与 kind 匹配"这条：把退款记成负数不会报错，但会同时让 Q5 逐用户对账与
# Q5b 流转守恒悄悄失真。
# ---------------------------------------------------------------------------
class WalletTx(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.RESTRICT, related_name='wallet_txs', db_column='user_id', db_index=False,
    )
    task = models.ForeignKey(
        Task, on_delete=models.RESTRICT, related_name='wallet_txs',
        null=True, blank=True, db_column='task_id', db_index=False,
    )
    kind = models.CharField(max_length=20, choices=TxKind.choices)
    amount_cents = models.IntegerField()
    balance_after_cents = models.PositiveIntegerField()
    remark = models.CharField(max_length=200, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'errand_wallettx'
        indexes = [models.Index(fields=['user', 'created_at'], name='idx_tx_user')]
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=TxKind.values), name='ck_tx_kind_valid',
            ),
            models.CheckConstraint(
                condition=~Q(amount_cents=0), name='ck_tx_amount_nonzero',
            ),
            # credit kinds are positive, escrow freeze is negative, adjust is free
            models.CheckConstraint(
                condition=(
                    Q(kind__in=[TxKind.TOPUP, TxKind.ESCROW_RELEASE_IN,
                                TxKind.COMMISSION, TxKind.REFUND])
                    & Q(amount_cents__gt=0)
                ) | (
                    Q(kind=TxKind.ESCROW_FREEZE) & Q(amount_cents__lt=0)
                ) | Q(kind=TxKind.ADJUST),
                name='ck_tx_sign_matches_kind',
            ),
            # money must be traceable to an order, except topup and manual adjust
            models.CheckConstraint(
                condition=Q(kind__in=[TxKind.TOPUP, TxKind.ADJUST])
                | Q(task__isnull=False),
                name='ck_tx_task_required',
            ),
        ]


# ---------------------------------------------------------------------------
# [A07] - errand_review (one review per order)
#
# OneToOneField gives UNIQUE(task_id) for free, and it is also the index used to
# answer "has this order been reviewed?" for TaskDetail.has_review.
# The aggregate on User (rating_sum, rating_count) must be updated in the same
# transaction as the insert - see S13; R10 recomputes it to catch drift.
#
# 中文：一单一评。OneToOneField 直接得到 `UNIQUE(task_id)`，它也正好是详情页判断
# `has_review` 时用的索引。`rating_sum/rating_count` 必须与插入评价在同一事务里累加
# （见 S13），R10 用重算来发现漂移。
# ---------------------------------------------------------------------------
class Review(models.Model):
    task = models.OneToOneField(
        Task, on_delete=models.RESTRICT, related_name='review', db_column='task_id',
    )
    reviewer = models.ForeignKey(
        User, on_delete=models.RESTRICT, related_name='reviews_written',
        db_column='reviewer_id', db_index=False,
    )
    reviewee = models.ForeignKey(
        User, on_delete=models.RESTRICT, related_name='reviews_received',
        db_column='reviewee_id', db_index=False,
    )
    rating = models.PositiveSmallIntegerField()
    tags = models.CharField(max_length=120, null=True, blank=True)
    comment = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'errand_review'
        indexes = [
            models.Index(fields=['reviewee', 'created_at'], name='idx_review_reviewee'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name='ck_review_rating_range',
            ),
            models.CheckConstraint(
                condition=~Q(reviewer=F('reviewee')), name='ck_review_no_self',
            ),
        ]


# ---------------------------------------------------------------------------
# [A08] - errand_dispute (complaint and arbitration record)
#
# The conditional UniqueConstraint uq_dispute_open makes "at most one unresolved
# dispute per order" a database invariant, so a double submit cannot open two
# tickets. Terminal rows must keep the full verdict: timestamp, handler and a
# non-blank note - which is exactly what F33 requires.
#
# 中文：纠纷表。条件唯一约束 `uq_dispute_open` 把"一单最多一条未决纠纷"变成数据库不变式，
# 连点两次提交也只会产生一张仲裁单。终态行必须带齐裁决三件套：时间戳、裁决人、非空备注，
# 与 F33 的必填要求一致。
# ---------------------------------------------------------------------------
class Dispute(models.Model):
    task = models.ForeignKey(
        Task, on_delete=models.RESTRICT, related_name='disputes', db_column='task_id', db_index=False,
    )
    opened_by = models.ForeignKey(
        User, on_delete=models.RESTRICT, related_name='disputes_opened',
        db_column='opened_by_id', db_index=False,
    )
    reason = models.CharField(max_length=20, choices=DisputeReason.choices)
    description = models.TextField(
        validators=[MinLengthValidator(10), MaxLengthValidator(1000)],
    )
    status = models.CharField(
        max_length=10, choices=DisputeStatus.choices, default=DisputeStatus.OPEN,
    )
    handler = models.ForeignKey(
        User, on_delete=models.RESTRICT, related_name='disputes_handled',
        null=True, blank=True, db_column='handler_id', db_index=False,
    )
    resolution_note = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'errand_dispute'
        indexes = [
            models.Index(fields=['status', 'created_at'], name='idx_dispute_status'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(reason__in=DisputeReason.values),
                name='ck_dispute_reason_valid',
            ),
            models.CheckConstraint(
                condition=Q(status__in=DisputeStatus.values),
                name='ck_dispute_status_valid',
            ),
            models.UniqueConstraint(
                fields=['task'],
                condition=Q(status__in=DISPUTE_IN_FLIGHT),
                name='uq_dispute_open',
            ),
            # a closed dispute keeps its verdict
            models.CheckConstraint(
                condition=Q(status__in=DISPUTE_IN_FLIGHT)
                | (
                    Q(resolved_at__isnull=False)
                    & Q(handler__isnull=False)
                    & Q(resolution_note__isnull=False)
                    & ~Q(resolution_note='')
                ),
                name='ck_dispute_resolution_complete',
            ),
            # an unresolved dispute has no verdict yet
            models.CheckConstraint(
                condition=~Q(status__in=DISPUTE_IN_FLIGHT)
                | Q(resolved_at__isnull=True),
                name='ck_dispute_open_has_no_verdict',
            ),
        ]
        ordering = ['-created_at']


# ---------------------------------------------------------------------------
# Rules that live outside the ORM and outside this file
#
# Kept in schema.sql only (Django cannot express them as a column CHECK):
#   * length ranges: username 3-30, email 5-254 containing '@',
#     description 10-1000, remark/note/comment/tags upper bounds
#   * deadline text format (GLOB guard) - protects string comparisons in Q1
#   * partial-index details are expressed in Meta above, so these DO match
#
# Enforced in the service layer (need other rows or tables):
#   * a runner may not bid on their own order, and fee <= reward      -> S05
#   * only participants may open a dispute; opening flips task.status -> S15
#   * reviewer must be the requester, reviewee the runner, task done  -> S13
#   * legal status transitions                                       -> S18
#
# 中文：两处规则不在本文件里。只写在 schema.sql 的（Django 无法表达为列级 CHECK）：
# 长度区间、email 含 '@'、description 长度、deadline 的文本格式（GLOB 守卫，保护 Q1 的
# 字符串比较）。由服务层负责的（需要读其他行或表）：不能投自己的单且报价不超悬赏（S05）、
# 只有当事人能申诉且申诉要同步改订单状态（S15）、评价人/被评价人/订单状态（S13）、
# 合法状态迁移（S18）。
# ---------------------------------------------------------------------------
