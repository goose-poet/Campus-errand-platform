"""Creation and owner cancellation share one transaction with D's wallet ledger."""
from django.db.models import F
from django.utils import timezone

from errand.models import BidStatus, Task, TaskItem, TaskLog, TaskStatus
from errand.utils import BusinessError
from .bid_service import get_task, task_detail_data, retry_transaction
from .rules import InvalidTransition, OrderState, Viewer, assert_user_action
from .wallet_service import freeze, refund_escrow


@retry_transaction
def create_task(requester, payload):
    fields = payload.copy()
    items = fields.pop('items', [])
    task = Task.objects.create(requester=requester, **fields)
    # The wallet ledger needs the task FK. An unsuccessful CAS rolls the insert
    # back with the rest of the outer transaction.
    balance = freeze(requester, task, task.escrow_cents)
    TaskItem.objects.bulk_create([TaskItem(task=task, **item) for item in items])
    TaskLog.objects.create(task=task, actor=requester, to_status=TaskStatus.OPEN)
    return {**task_detail_data(task, requester), 'wallet_balance_cents': balance}


@retry_transaction
def cancel_task(actor, task_id, reason):
    task = get_task(task_id)
    if actor.pk != task.requester_id:
        raise BusinessError('FORBIDDEN', '仅发布者可取消订单。')
    try:
        assert_user_action(OrderState(task.status, task.requester_id, task.runner_id),
                           Viewer(actor.pk), 'cancel', TaskStatus.CANCELLED)
    except InvalidTransition as exc:
        raise BusinessError('INVALID_STATE', '只能取消招募中的订单。') from exc
    changed = Task.objects.filter(pk=task.pk, requester=actor, status=TaskStatus.OPEN,
                                  version=task.version).update(
        status=TaskStatus.CANCELLED, version=F('version') + 1,
        cancelled_at=timezone.now(), cancel_reason=reason,
    )
    if changed != 1:
        raise BusinessError('INVALID_STATE', '订单状态已变化。')
    amount = refund_escrow(task)
    task.bids.filter(status=BidStatus.PENDING).update(status=BidStatus.REJECTED)
    TaskLog.objects.create(task=task, actor=actor, from_status=TaskStatus.OPEN,
                           to_status=TaskStatus.CANCELLED, note=reason)
    task.refresh_from_db()
    return {**task_detail_data(task, actor), 'refund_cents': amount}
