from django.utils import timezone
from rest_framework.exceptions import NotFound

from errand.models import BidStatus, DISPUTE_IN_FLIGHT, Dispute, DisputeStatus, Role, TaskStatus
from errand.utils import BusinessError
from .bid_service import get_task, retry_transaction
from .order_service import record_transition, settle_completed_task
from .wallet_service import refund_escrow


DISPUTABLE = (TaskStatus.OPEN, TaskStatus.MATCHED, TaskStatus.PURCHASING, TaskStatus.DELIVERING)


@retry_transaction
def open_dispute(actor, task_id, reason, description):
    task = get_task(task_id)
    if actor.pk not in (task.requester_id, task.runner_id):
        raise BusinessError('FORBIDDEN', '仅订单双方可申诉。')
    if task.disputes.filter(status__in=DISPUTE_IN_FLIGHT).exists():
        raise BusinessError('DUPLICATE', '已有待处理的申诉。')
    if task.status not in DISPUTABLE:
        raise BusinessError('INVALID_STATE', '当前状态不能申诉。')
    record_transition(task, actor, TaskStatus.DISPUTED)
    return Dispute.objects.create(task=task, opened_by=actor, reason=reason, description=description)


@retry_transaction
def resolve_dispute(admin, dispute_id, action, note):
    if admin.role != Role.ADMIN:
        raise BusinessError('FORBIDDEN', '仅管理员可裁决。')
    try:
        dispute = Dispute.objects.select_related('task').get(pk=dispute_id)
    except (Dispute.DoesNotExist, OverflowError) as exc:
        raise NotFound('纠纷不存在。') from exc
    task = dispute.task
    outcomes = {'refund': DisputeStatus.REFUNDED, 'release': DisputeStatus.RELEASED,
                'reject': DisputeStatus.REJECTED}
    if action not in outcomes or not note.strip():
        raise BusinessError('VALIDATION_ERROR', '请选择裁决方式并填写备注。')
    if task.status != TaskStatus.DISPUTED or not Dispute.objects.filter(
        pk=dispute.pk, status__in=DISPUTE_IN_FLIGHT
    ).update(status=outcomes[action], handler=admin, resolved_at=timezone.now(), resolution_note=note):
        raise BusinessError('INVALID_STATE', '纠纷已处理或订单状态已变化。')

    funds = {}
    if action == 'refund':
        record_transition(task, admin, TaskStatus.CANCELLED, note,
                          cancelled_at=timezone.now(), cancel_reason=note[:200])
        funds['refund_cents'] = refund_escrow(task)
        task.bids.filter(status=BidStatus.PENDING).update(status=BidStatus.REJECTED)
    elif action == 'release':
        if task.runner_id is None:
            raise BusinessError('INVALID_STATE', '尚未选定跑腿员，无法放款。')
        record_transition(task, admin, TaskStatus.COMPLETED, note)
        funds = settle_completed_task(task)
    else:
        entry = task.logs.filter(to_status=TaskStatus.DISPUTED).order_by('-pk').first()
        if entry is None or entry.from_status not in DISPUTABLE:
            raise BusinessError('INVALID_STATE', '缺少申诉前的有效状态记录。')
        record_transition(task, admin, entry.from_status, note)

    dispute.refresh_from_db()
    return dispute, funds
