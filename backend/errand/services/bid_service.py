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
    'self_bid': ('FORBIDDEN', 'You cannot bid on your own task.'),
    'duplicate_bid': ('DUPLICATE', 'You have already bid on this task.'),
    'task_not_open': ('INVALID_STATE', 'The task is not recruiting.'),
    'bid_not_pending': ('INVALID_STATE', 'This bid is no longer valid.'),
    'not_requester': ('FORBIDDEN', 'Only the publisher can select a runner.'),
    'invalid_eta': ('VALIDATION_ERROR', 'Estimated time must be an integer between 1 and 600 minutes.'),
    'invalid_quote': ('VALIDATION_ERROR', 'Invalid offer format.'),
    'invalid_message': ('VALIDATION_ERROR', 'Invalid message, or it exceeds 255 characters.'),
    'low_credit': ('RULE_VIOLATION', 'Credit score is too low.'),
    'runner_not_approved': ('RULE_VIOLATION', 'The runner is not verified yet.'),
    'deadline_passed': ('RULE_VIOLATION', 'Bidding has closed for this task.'),
    'quote_above_reward': ('RULE_VIOLATION', 'Offer exceeds the task reward.'),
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
        raise NotFound('Task not found.') from exc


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
        raise NotFound('Bid not found.') from exc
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
        raise BusinessError('INVALID_STATE', 'The task status has changed.')
    bid.status = BidStatus.ACCEPTED
    bid.save(update_fields=['status'])
    task.bids.filter(status=BidStatus.PENDING).update(status=BidStatus.REJECTED)
    log_event(task.pk, requester, TaskStatus.OPEN, TaskStatus.MATCHED)
    task.refresh_from_db()
    return task_detail_data(task, requester)
