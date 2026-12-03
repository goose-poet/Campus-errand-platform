from rest_framework import serializers

from errand.models import Dispute, DisputeReason
from .fields import TextField
from .task import Integer


class OpenDisputeInput(serializers.Serializer):
    reason = serializers.ChoiceField(choices=DisputeReason.choices)
    description = TextField(min_length=10, max_length=1000)


class ResolveInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=('refund', 'release', 'reject'))
    note = TextField(max_length=255)


class DisputeOutput(serializers.ModelSerializer):
    task_title = serializers.CharField(source='task.title')

    class Meta:
        model = Dispute
        fields = ('id', 'task_id', 'task_title', 'opened_by_id', 'reason', 'description',
                  'status', 'handler_id', 'resolution_note', 'created_at', 'resolved_at')


class ReviewInput(serializers.Serializer):
    rating = Integer(min_value=1, max_value=5)
    tags = serializers.ListField(child=TextField(max_length=120), max_length=3, required=False)
    comment = TextField(max_length=255, allow_blank=True, required=False)


class StatsQuery(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=366, default=30)
