"""钱包记账、订单托管与对账服务。所有金额均为整数分。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from django.db import connection, transaction
from django.db.models import F, Sum
from django.utils import timezone

from errand.utils import BusinessError
from errand.models import Bid, Task, User, WalletTx

KIND_TOPUP = 'topup'
KIND_FREEZE = 'escrow_freeze'
KIND_RELEASE_IN = 'escrow_release_in'
KIND_COMMISSION = 'commission'
KIND_REFUND = 'refund'

PLATFORM_USERNAME = 'platform'
COMMISSION_RATE_PCT = 10
TOPUP_MIN_CENTS = 100
TOPUP_MAX_CENTS = 500_000
TOPUP_DAILY_LIMIT_CENTS = 500_000
LOCAL_TZ = ZoneInfo('Asia/Shanghai')
ACTIVE_STATUSES = ('open', 'matched', 'purchasing', 'delivering', 'disputed')


@dataclass(frozen=True)
class Settlement:
    runner_in: int
    commission: int
    refund_back: int

    @property
    def total(self) -> int:
        return self.runner_in + self.commission + self.refund_back


def split_settlement(
    escrow_total: int,
    est_cost: int,
    fee: int,
    rate_pct: int = COMMISSION_RATE_PCT,
) -> Settlement:
    """计算跑腿员到账、平台佣金和退回需求方的差额。"""
    for name, value in (('escrow_total', escrow_total), ('est_cost', est_cost), ('fee', fee)):
        if not isinstance(value, int) or value < 0:
            raise ValueError(f'{name} 必须是非负整数分，收到 {value!r}')
    if est_cost + fee > escrow_total:
        raise ValueError(f'垫付+跑腿费 {est_cost + fee} 超过托管额 {escrow_total}')

    commission = fee * rate_pct // 100
    return Settlement(
        runner_in=est_cost + fee - commission,
        commission=commission,
        refund_back=escrow_total - est_cost - fee,
    )


def local_day_start_utc(now_utc: datetime) -> datetime:
    """返回指定时刻所属北京时间自然日的起点，以 UTC 表示。"""
    if now_utc.tzinfo is None:
        raise ValueError('now_utc 必须带时区')
    local = now_utc.astimezone(LOCAL_TZ)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _post(user: User | int, delta: int, kind: str, task: Task | int | None = None) -> int:
    """在调用方的事务内更新余额并写入快照流水，返回新余额。"""
    if not connection.in_atomic_block:
        raise RuntimeError('_post 必须在 transaction.atomic 内调用')
    if not isinstance(delta, int) or delta == 0:
        raise ValueError(f'delta 必须是非零整数，收到 {delta!r}')

    user_id = user if isinstance(user, int) else user.pk
    task_id = task if task is None or isinstance(task, int) else task.pk
    users = User.objects.filter(pk=user_id)

    # 扣款条件与余额更新由同一条 SQL 语句执行。
    eligible_users = users.filter(balance_cents__gte=-delta) if delta < 0 else users
    if eligible_users.update(balance_cents=F('balance_cents') + delta) == 0:
        if delta < 0 and users.exists():
            raise BusinessError('INSUFFICIENT_BALANCE', 'Insufficient balance')
        raise BusinessError('NOT_FOUND', 'User not found')

    new_balance = users.values_list('balance_cents', flat=True).get()
    WalletTx.objects.create(
        user_id=user_id,
        task_id=task_id,
        kind=kind,
        amount_cents=delta,
        balance_after_cents=new_balance,
    )
    if isinstance(user, User):
        user.balance_cents = new_balance
    return new_balance


def _platform_user_id() -> int:
    try:
        return User.objects.values_list('pk', flat=True).get(username=PLATFORM_USERNAME)
    except User.DoesNotExist:
        raise RuntimeError(f'缺少平台账户 {PLATFORM_USERNAME!r}，请先跑种子脚本或迁移') from None


def _require_positive_int(amount_cents: object, field: str = 'amount_cents') -> None:
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int) or amount_cents <= 0:
        raise BusinessError(
            'VALIDATION_ERROR', '金额必须是正整数（分）', fields={field: 'must be a positive integer'}
        )


def escrow_outstanding(task: Task | int) -> int:
    """按该订单全部关联流水的有符号净额计算剩余托管。"""
    task_id = task if isinstance(task, int) else task.pk
    total = WalletTx.objects.filter(task_id=task_id).aggregate(total=Sum('amount_cents'))
    return -(total['total'] or 0)


def _frozen_total(task_id: int) -> int:
    total = WalletTx.objects.filter(task_id=task_id, kind=KIND_FREEZE).aggregate(
        total=Sum('amount_cents')
    )
    return -(total['total'] or 0)


@transaction.atomic
def freeze(user: User, task: Task, amount_cents: int) -> int:
    """S08 下单冻结，返回需求方新余额。应与建单处于同一外层事务。"""
    _require_positive_int(amount_cents)
    return _post(user, -amount_cents, KIND_FREEZE, task)


@transaction.atomic
def refund(user: User, task: Task, amount_cents: int) -> int:
    """S10 按指定金额退款，返回收款方新余额。"""
    _require_positive_int(amount_cents)
    outstanding = escrow_outstanding(task)
    if amount_cents > outstanding:
        raise BusinessError('INVALID_STATE', f'Refund {amount_cents} exceeds remaining escrow {outstanding}')
    return _post(user, amount_cents, KIND_REFUND, task)


@transaction.atomic
def refund_escrow(task: Task) -> int:
    """将订单剩余托管全额退回需求方，返回实际退款金额。"""
    outstanding = escrow_outstanding(task)
    if outstanding <= 0:
        raise BusinessError('INVALID_STATE', 'No refundable escrow for this task')
    _post(task.requester_id, outstanding, KIND_REFUND, task)
    return outstanding


def _actual_fee(task: Task) -> int:
    quoted = (
        Bid.objects.filter(task_id=task.pk, status='accepted')
        .values_list('quoted_fee_cents', flat=True)
        .first()
    )
    return task.reward_cents if quoted is None else min(quoted, task.reward_cents)


@transaction.atomic
def release(task: Task) -> dict[str, int]:
    """S09 分账。调用方负责在同一外层事务内用条件更新完成订单。"""
    if task.runner_id is None:
        raise BusinessError('INVALID_STATE', 'No runner on this task; cannot release funds')

    outstanding = escrow_outstanding(task)
    if outstanding <= 0 or outstanding != _frozen_total(task.pk):
        raise BusinessError('INVALID_STATE', 'Escrow for this task is already settled or refunded')

    est_cost = task.est_cost_cents or 0
    fee = _actual_fee(task)
    try:
        settlement = split_settlement(outstanding, est_cost, fee)
    except ValueError as exc:
        raise BusinessError('INVALID_STATE', f'Escrow does not match the task amount: {exc}') from None

    # 余额更新只产生非零流水。
    if settlement.runner_in:
        _post(task.runner_id, settlement.runner_in, KIND_RELEASE_IN, task)
    if settlement.commission:
        _post(_platform_user_id(), settlement.commission, KIND_COMMISSION, task)
    if settlement.refund_back:
        _post(task.requester_id, settlement.refund_back, KIND_REFUND, task)

    return {
        'runner_in': settlement.runner_in,
        'commission': settlement.commission,
        'refund_back': settlement.refund_back,
    }


def topup_used_today(user: User | int, now: datetime | None = None) -> int:
    """计算用户在北京时间当日已充值的金额。"""
    user_id = user if isinstance(user, int) else user.pk
    start = local_day_start_utc(now or timezone.now())
    total = WalletTx.objects.filter(
        user_id=user_id, kind=KIND_TOPUP, created_at__gte=start
    ).aggregate(total=Sum('amount_cents'))
    return total['total'] or 0


@transaction.atomic
def topup(user: User, amount_cents: int) -> dict[str, int]:
    """S11 模拟充值，返回钱包汇总。IMMEDIATE 事务串行化查限额与入账。"""
    _require_positive_int(amount_cents)
    if not TOPUP_MIN_CENTS <= amount_cents <= TOPUP_MAX_CENTS:
        raise BusinessError(
            'VALIDATION_ERROR',
            'A single top-up must be between 1 and 5000 CNY',
            fields={'amount_cents': f'{TOPUP_MIN_CENTS}–{TOPUP_MAX_CENTS}'},
        )

    used = topup_used_today(user)
    if used + amount_cents > TOPUP_DAILY_LIMIT_CENTS:
        remaining = TOPUP_DAILY_LIMIT_CENTS - used
        raise BusinessError(
            'RULE_VIOLATION', f'Daily top-up limit reached; {remaining / 100:.2f} CNY remaining'
        )

    _post(user, amount_cents, KIND_TOPUP)
    return summary(user)


def summary(user: User | int) -> dict[str, int]:
    """S12 返回可用余额、剩余托管和累计收支。"""
    user_id = user if isinstance(user, int) else user.pk
    balance = User.objects.values_list('balance_cents', flat=True).get(pk=user_id)

    # 订单的托管余额须计入需求方、跑腿员和平台的关联流水。
    escrow_total = WalletTx.objects.filter(task__requester_id=user_id).aggregate(
        total=Sum('amount_cents')
    )
    escrow = -(escrow_total['total'] or 0)

    relevant_kinds = (KIND_FREEZE, KIND_REFUND, KIND_RELEASE_IN, KIND_COMMISSION)
    amounts = dict(
        WalletTx.objects.filter(user_id=user_id, kind__in=relevant_kinds)
        .order_by()
        .values('kind')
        .annotate(total=Sum('amount_cents'))
        .values_list('kind', 'total')
    )
    income = amounts.get(KIND_RELEASE_IN, 0) + amounts.get(KIND_COMMISSION, 0)
    expense = -amounts.get(KIND_FREEZE, 0) - amounts.get(KIND_REFUND, 0) - escrow

    return {
        'balance_cents': balance,
        'escrow_cents': escrow,
        'income_cents': income,
        'expense_cents': expense,
    }


def expected_escrow(task: Task) -> int:
    """按订单状态和金额计算应托管额。"""
    if task.status in ACTIVE_STATUSES:
        return task.reward_cents + (task.est_cost_cents or 0)
    return 0


def escrow_mismatches() -> list[dict]:
    """列出流水托管额与订单应托管额不符的订单。"""
    rows = []
    for task in Task.objects.only('pk', 'status', 'reward_cents', 'est_cost_cents'):
        actual = escrow_outstanding(task.pk)
        expected = expected_escrow(task)
        if actual != expected:
            rows.append(
                {
                    'task_id': task.pk,
                    'status': task.status,
                    'ledger_escrow': actual,
                    'expected': expected,
                }
            )
    return rows


def ledger_conservation_gap() -> int:
    """Q5b 全局差额等于全部流水减充值，再加订单应托管额。"""
    total = WalletTx.objects.aggregate(total=Sum('amount_cents'))['total'] or 0
    topups = (
        WalletTx.objects.filter(kind=KIND_TOPUP).aggregate(total=Sum('amount_cents'))['total'] or 0
    )
    active_tasks = Task.objects.filter(status__in=ACTIVE_STATUSES).only(
        'status', 'reward_cents', 'est_cost_cents'
    )
    return total - topups + sum(expected_escrow(task) for task in active_tasks)


def reconcile_mismatches() -> list[dict]:
    """Q5 列出余额与流水净额不符的账户，包含平台账户。"""
    rows = []
    for user_id, balance in User.objects.values_list('pk', 'balance_cents'):
        total = (
            WalletTx.objects.filter(user_id=user_id).aggregate(total=Sum('amount_cents'))['total']
            or 0
        )
        if total != balance:
            rows.append(
                {
                    'user_id': user_id,
                    'balance_cents': balance,
                    'ledger_net': total,
                    'diff': balance - total,
                }
            )
    return rows
