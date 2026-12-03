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
        raise BusinessError('FORBIDDEN', '仅发布者可评价。')
    if task.status != TaskStatus.COMPLETED:
        raise BusinessError('INVALID_STATE', '订单完成后才能评价。')
    if Review.objects.filter(task=task).exists():
        raise BusinessError('DUPLICATE', '这张订单已评价。')
    encoded = json.dumps(tags, ensure_ascii=False, separators=(',', ':')) if tags else None
    if encoded and len(encoded) > 120:
        raise BusinessError('VALIDATION_ERROR', '标签总长度超限。')
    review = Review.objects.create(task=task, reviewer=reviewer, reviewee_id=task.runner_id,
                                   rating=rating, tags=encoded, comment=comment)
    changes = {'rating_sum': F('rating_sum') + rating, 'rating_count': F('rating_count') + 1}
    if rating <= 2:
        changes['credit_score'] = Greatest(F('credit_score') - 5, 0)
    User.objects.filter(pk=task.runner_id).update(**changes)
    return review
