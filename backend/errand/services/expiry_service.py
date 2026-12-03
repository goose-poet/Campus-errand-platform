from django.utils import timezone

from errand.models import BidStatus, Task, TaskStatus
from .bid_service import retry_transaction
from .order_service import record_transition
from .wallet_service import refund_escrow


@retry_transaction
def _expire_one(task_id, cutoff):
    task = Task.objects.filter(pk=task_id, status=TaskStatus.OPEN, deadline__lte=cutoff).first()
    if task is None:
        return False
    record_transition(task, None, TaskStatus.EXPIRED)
    refund_escrow(task)
    task.bids.filter(status=BidStatus.PENDING).update(status=BidStatus.REJECTED)
    return True


def close_expired_tasks(limit=100):
    if type(limit) is not int or limit < 1:
        raise ValueError('limit must be a positive batch size')
    cutoff = timezone.now()
    candidates = Task.objects.filter(status=TaskStatus.OPEN, deadline__lte=cutoff)
    last_pk = count = 0
    while True:
        ids = list(candidates.filter(pk__gt=last_pk).order_by('pk').values_list('pk', flat=True)[:limit])
        if not ids:
            return count
        for task_id in ids:
            count += _expire_one(task_id, cutoff)
        last_pk = ids[-1]
