"""Order lifecycle transitions share one transaction with D's wallet ledger."""
from django.db.models import F
from django.db.models.functions import Least
from django.utils import timezone

from errand.models import BidStatus, Task, TaskItem, TaskStatus, User
from errand.permissions import is_requester
from errand.serializers.task import task_detail_data
from errand.utils import BusinessError, log_event
from .bid_service import get_task, retry_transaction
from .rules import ActionForbidden, InvalidTransition, OrderState, Viewer, assert_user_action
from .wallet_service import freeze, refund_escrow, release


@retry_transaction
def create_task(requester, payload):
    fields = payload.copy()
    items = fields.pop('items', [])
    task = Task.objects.create(requester=requester, **fields)
    # The wallet ledger needs the task FK. An unsuccessful CAS rolls the insert
    # back with the rest of the outer transaction.
    balance = freeze(requester, task, task.escrow_cents)
    TaskItem.objects.bulk_create([TaskItem(task=task, **item) for item in items])
    log_event(task.pk, requester, None, TaskStatus.OPEN)
    return {**task_detail_data(task, requester), 'wallet_balance_cents': balance}


@retry_transaction
def cancel_task(actor, task_id, reason):
    task = get_task(task_id)
    if not is_requester(actor, task):
        raise BusinessError('FORBIDDEN', 'Only the publisher can cancel this task.')
    try:
        assert_user_action(OrderState(task.status, task.requester_id, task.runner_id),
                           Viewer(actor.pk), 'cancel', TaskStatus.CANCELLED)
    except InvalidTransition as exc:
        raise BusinessError('INVALID_STATE', 'Only recruiting tasks can be cancelled.') from exc
    changed = Task.objects.filter(pk=task.pk, requester=actor, status=TaskStatus.OPEN,
                                  version=task.version).update(
        status=TaskStatus.CANCELLED, version=F('version') + 1,
        cancelled_at=timezone.now(), cancel_reason=reason,
    )
    if changed != 1:
        raise BusinessError('INVALID_STATE', 'The task status has changed.')
    amount = refund_escrow(task)
    task.bids.filter(status=BidStatus.PENDING).update(status=BidStatus.REJECTED)
    log_event(task.pk, actor, TaskStatus.OPEN, TaskStatus.CANCELLED, note=reason)
    task.refresh_from_db()
    return {**task_detail_data(task, actor), 'refund_cents': amount}


def _transition(actor, task_id, target, note):
    task = get_task(task_id)
    previous = task.status
    try:
        assert_user_action(OrderState(previous, task.requester_id, task.runner_id),
                           Viewer(actor.pk), 'advance', target)
    except ActionForbidden as exc:
        raise BusinessError('FORBIDDEN', str(exc)) from exc
    except InvalidTransition as exc:
        raise BusinessError('INVALID_STATE', str(exc)) from exc

    return record_transition(task, actor, target, note)


def record_transition(task, actor, target, note=None, **extra):
    """Persist a checked transition inside the caller's transaction."""
    previous = task.status
    fields = {**extra, 'status': target, 'version': F('version') + 1}
    if target == TaskStatus.COMPLETED:
        fields['completed_at'] = timezone.now()
    changed = Task.objects.filter(pk=task.pk, status=previous, version=task.version).update(**fields)
    if changed != 1:
        raise BusinessError('INVALID_STATE', 'The task status has changed.')
    task.refresh_from_db()
    log_event(task.pk, actor, previous, target, note=note)
    return task


@retry_transaction
def confirm_receipt(requester, task_id, note=None):
    task = _transition(requester, task_id, TaskStatus.COMPLETED, note)
    settle_completed_task(task)
    return task_detail_data(task, requester)


def settle_completed_task(task):
    settlement = release(task)
    User.objects.filter(pk=task.runner_id).update(
        completed_orders=F('completed_orders') + 1,
        credit_score=Least(F('credit_score') + 1, 150),
    )
    return settlement


@retry_transaction
def _advance_delivery(actor, task_id, to_status, note):
    task = _transition(actor, task_id, to_status, note)
    return task_detail_data(task, actor)


def advance_status(actor, task_id, to_status, note=None):
    if to_status == TaskStatus.COMPLETED:
        return confirm_receipt(actor, task_id, note)
    return _advance_delivery(actor, task_id, to_status, note)
