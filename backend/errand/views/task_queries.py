"""HTTP parameters for A's board_page and my_tasks selectors."""
from rest_framework import serializers

from errand.models import Category, TaskStatus, Urgency
from errand.selectors.task import DEFAULT_PAGE_SIZE, SORTS


class PageQuery(serializers.Serializer):
    page = serializers.IntegerField(default=1)
    page_size = serializers.IntegerField(default=DEFAULT_PAGE_SIZE)
    status = serializers.CharField(required=False)

    def validate_status(self, value):
        statuses = [item.strip() for item in value.split(',')]
        if any(item not in TaskStatus.values for item in statuses):
            raise serializers.ValidationError('包含未知订单状态。')
        return statuses


class BoardQuery(PageQuery):
    category = serializers.ChoiceField(choices=Category.values, required=False)
    urgency = serializers.ChoiceField(choices=Urgency.values, required=False)
    sort = serializers.ChoiceField(choices=list(SORTS), required=False)
    q = serializers.CharField(required=False, allow_blank=True)


class MineQuery(PageQuery):
    role = serializers.ChoiceField(choices=('requester', 'runner'))
