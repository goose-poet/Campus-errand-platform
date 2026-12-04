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
        raise BusinessError('FORBIDDEN', 'Only the two parties of this task can raise a dispute.')
    if task.disputes.filter(status__in=DISPUTE_IN_FLIGHT).exists():
        raise BusinessError('DUPLICATE', 'A dispute is already in progress.')
    if task.status not in DISPUTABLE:
        raise BusinessError('INVALID_STATE', 'This status does not allow a dispute.')
    record_transition(task, actor, TaskStatus.DISPUTED)
    return Dispute.objects.create(task=task, opened_by=actor, reason=reason, description=description)


@retry_transaction
def resolve_dispute(admin, dispute_id, action, note):
    if admin.role != Role.ADMIN:
        raise BusinessError('FORBIDDEN', 'Only an administrator can rule on this dispute.')
    try:
        dispute = Dispute.objects.select_related('task').get(pk=dispute_id)
    except (Dispute.DoesNotExist, OverflowError) as exc:
        raise NotFound('Dispute not found.') from exc
    task = dispute.task
    outcomes = {'refund': DisputeStatus.REFUNDED, 'release': DisputeStatus.RELEASED,
                'reject': DisputeStatus.REJECTED}
    if action not in outcomes or not note.strip():
        raise BusinessError('VALIDATION_ERROR', 'Choose a resolution and add a note.')
    if task.status != TaskStatus.DISPUTED or not Dispute.objects.filter(
        pk=dispute.pk, status__in=DISPUTE_IN_FLIGHT
    ).update(status=outcomes[action], handler=admin, resolved_at=timezone.now(), resolution_note=note):
        raise BusinessError('INVALID_STATE', 'The dispute was resolved or the task status changed.')

    funds = {}
    if action == 'refund':
        record_transition(task, admin, TaskStatus.CANCELLED, note,
                          cancelled_at=timezone.now(), cancel_reason=note[:200])
        funds['refund_cents'] = refund_escrow(task)
        task.bids.filter(status=BidStatus.PENDING).update(status=BidStatus.REJECTED)
    elif action == 'release':
        if task.runner_id is None:
            raise BusinessError('INVALID_STATE', 'No runner selected; cannot release funds.')
        record_transition(task, admin, TaskStatus.COMPLETED, note)
        funds = settle_completed_task(task)
    else:
        entry = task.logs.filter(to_status=TaskStatus.DISPUTED).order_by('-pk').first()
        if entry is None or entry.from_status not in DISPUTABLE:
            raise BusinessError('INVALID_STATE', 'Missing the pre-dispute status record.')
        record_transition(task, admin, entry.from_status, note)

    dispute.refresh_from_db()
    return dispute, funds
