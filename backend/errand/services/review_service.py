import json

from django.db.models import F
from django.db.models.functions import Greatest

from errand.models import Review, TaskStatus, User
from errand.utils import BusinessError
from .bid_service import get_task, retry_transaction


@retry_transaction
def submit_review(reviewer, task_id, rating, tags=None, comment=None):
    task = get_task(task_id)
    if reviewer.pk != task.requester_id:
        raise BusinessError('FORBIDDEN', 'Only the publisher can review this task.')
    if task.status != TaskStatus.COMPLETED:
        raise BusinessError('INVALID_STATE', 'Reviews are allowed only after the task is completed.')
    if Review.objects.filter(task=task).exists():
        raise BusinessError('DUPLICATE', 'This task has already been reviewed.')
    encoded = json.dumps(tags, ensure_ascii=False, separators=(',', ':')) if tags else None
    if encoded and len(encoded) > 120:
        raise BusinessError('VALIDATION_ERROR', 'Tag length exceeds the limit.')
    review = Review.objects.create(task=task, reviewer=reviewer, reviewee_id=task.runner_id,
                                   rating=rating, tags=encoded, comment=comment)
    changes = {'rating_sum': F('rating_sum') + rating, 'rating_count': F('rating_count') + 1}
    if rating <= 2:
        changes['credit_score'] = Greatest(F('credit_score') - 5, 0)
    User.objects.filter(pk=task.runner_id).update(**changes)
    return review
