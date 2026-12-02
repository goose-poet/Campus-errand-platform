"""F15–F17 transactions against the shared SQLite models."""
from functools import partial, wraps

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import NotFound

from errand.models import Bid, BidStatus, Task, TaskStatus, User
from errand.serializers.bid import BidSerializer
from errand.serializers.task import task_detail_data
from errand.utils import BusinessError, log_event, retry_on_locked
from .bid_rules import BidRuleViolation, validate_bid, validate_selection


_ERRORS = {
    'self_bid': ('FORBIDDEN', '不能给自己发布的订单投标。'),
    'duplicate_bid': ('DUPLICATE', '你已对这张订单投过标。'),
    'task_not_open': ('INVALID_STATE', '订单不在招募中。'),
    'bid_not_pending': ('INVALID_STATE', '该投标已失效。'),
    'not_requester': ('FORBIDDEN', '仅发布者可选人。'),
    'invalid_eta': ('VALIDATION_ERROR', '预计时间必须是 1 到 600 的整数分钟。'),
    'invalid_quote': ('VALIDATION_ERROR', '报价格式无效。'),
    'invalid_message': ('VALIDATION_ERROR', '投标留言格式无效或超过 255 字。'),
    'low_credit': ('RULE_VIOLATION', '信用分不足。'),
    'runner_not_approved': ('RULE_VIOLATION', '跑腿员尚未获得认证。'),
    'deadline_passed': ('RULE_VIOLATION', '订单投标已截止。'),
    'quote_above_reward': ('RULE_VIOLATION', '报价超过订单悬赏。'),
}


def retry_transaction(operation):
    atomic_operation = transaction.atomic(operation)

    @wraps(operation)
    def run(*args, **kwargs):
        return retry_on_locked(partial(atomic_operation, *args, **kwargs))

    return run


def get_task(task_id):
    try:
        return Task.objects.get(pk=task_id)
    except (Task.DoesNotExist, OverflowError) as exc:
        raise NotFound('订单不存在。') from exc


def list_bids(viewer, task_id):
    task = get_task(task_id)
    bids = task.bids.select_related('runner')
    if viewer.pk != task.requester_id:
        bids = bids.filter(runner=viewer)
    return BidSerializer(bids.order_by('created_at', 'pk'), many=True).data


@retry_transaction
def submit_bid(runner, task_id, eta_minutes, quoted_fee_cents, message):
    task = get_task(task_id)
    runner = User.objects.get(pk=runner.pk)
    try:
        validate_bid(runner_id=runner.pk, requester_id=task.requester_id,
                     runner_status=runner.runner_status, credit_score=runner.credit_score,
                     task_status=task.status, already_bid=task.bids.filter(runner=runner).exists(),
                     now=timezone.now(), deadline=task.deadline, reward_cents=task.reward_cents,
                     eta_minutes=eta_minutes, quoted_fee_cents=quoted_fee_cents, message=message)
    except BidRuleViolation as exc:
        raise BusinessError(*_ERRORS[exc.reason]) from exc
    bid = Bid.objects.create(task=task, runner=runner, eta_minutes=eta_minutes,
                             quoted_fee_cents=quoted_fee_cents, message=message)
    return BidSerializer(bid).data


@retry_transaction
def accept_bid(requester, bid_id):
    try:
        bid = Bid.objects.select_related('task').get(pk=bid_id)
    except (Bid.DoesNotExist, OverflowError) as exc:
        raise NotFound('投标不存在。') from exc
    task = bid.task
    try:
        validate_selection(viewer_id=requester.pk, requester_id=task.requester_id,
                           task_status=task.status, bid_status=bid.status)
    except BidRuleViolation as exc:
        raise BusinessError(*_ERRORS[exc.reason]) from exc
    affected = Task.objects.filter(pk=task.pk, requester=requester, status=TaskStatus.OPEN,
                                   version=task.version).update(
        runner_id=bid.runner_id, status=TaskStatus.MATCHED,
        accepted_at=timezone.now(), version=F('version') + 1,
    )
    if affected != 1:
        raise BusinessError('INVALID_STATE', '订单状态已变化。')
    bid.status = BidStatus.ACCEPTED
    bid.save(update_fields=['status'])
    task.bids.filter(status=BidStatus.PENDING).update(status=BidStatus.REJECTED)
    log_event(task.pk, requester, TaskStatus.OPEN, TaskStatus.MATCHED)
    task.refresh_from_db()
    return task_detail_data(task, requester)
