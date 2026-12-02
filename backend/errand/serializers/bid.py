"""Bid representation shared by submission, bid lists and task details."""
from rest_framework import serializers

from errand.models import Bid


class BidSerializer(serializers.ModelSerializer):
    runner_id = serializers.IntegerField(read_only=True)
    runner_name = serializers.CharField(source='runner.username', read_only=True)
    runner_rating = serializers.FloatField(source='runner.rating_avg', read_only=True)

    class Meta:
        model = Bid
        fields = ('id', 'runner_id', 'runner_name', 'runner_rating', 'quoted_fee_cents',
                  'eta_minutes', 'status')
        read_only_fields = fields
