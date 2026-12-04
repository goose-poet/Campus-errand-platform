"""Task queries, order input validation and viewer-specific detail responses."""
from django.utils import timezone
from rest_framework import serializers

from errand.models import BidStatus, Category, Review, TaskStatus, Urgency
from errand.selectors.task import SORTS
from errand.services.rules import OrderState, Viewer, estimate_print_price, validate_print_field_scope
from errand.services.task_detail import detail_viewer_fields
from errand.utils import DEFAULT_PAGE_SIZE
from .bid import BidSerializer
from .fields import TextField


class StatusInput(serializers.Serializer):
    to_status = serializers.ChoiceField(choices=(
        TaskStatus.PURCHASING, TaskStatus.DELIVERING, TaskStatus.COMPLETED,
    ))
    note = TextField(max_length=255, required=False, allow_blank=True)


class PageQuery(serializers.Serializer):
    page = serializers.IntegerField(default=1)
    page_size = serializers.IntegerField(default=DEFAULT_PAGE_SIZE)
    status = serializers.CharField(required=False)

    def validate_status(self, value):
        statuses = [item.strip() for item in value.split(',')]
        if any(item not in TaskStatus.values for item in statuses):
            raise serializers.ValidationError('Unknown task status.')
        return statuses


class BoardQuery(PageQuery):
    category = serializers.ChoiceField(choices=Category.values, required=False)
    urgency = serializers.ChoiceField(choices=Urgency.values, required=False)
    sort = serializers.ChoiceField(choices=list(SORTS), required=False)
    q = serializers.CharField(required=False, allow_blank=True)


class MineQuery(PageQuery):
    role = serializers.ChoiceField(choices=('requester', 'runner'))


class Integer(serializers.IntegerField):
    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail('invalid')
        return super().to_internal_value(data)


class ItemInput(serializers.Serializer):
    item_name = TextField(max_length=120)
    quantity = Integer(min_value=1, max_value=99)
    unit_price_cents = Integer(min_value=0, max_value=100000)
    note = TextField(max_length=200, required=False, allow_null=True, allow_blank=True)


class CreateInput(serializers.Serializer):
    title = TextField(min_length=2, max_length=120)
    category = serializers.ChoiceField(choices=Category.choices)
    pickup_location = TextField(max_length=120)
    dropoff_location = TextField(max_length=120)
    description = TextField(required=False, allow_null=True, allow_blank=True)
    contact_phone = TextField(min_length=8, max_length=20, required=False, allow_null=True)
    reward_cents = Integer(min_value=100, max_value=50000)
    est_cost_cents = Integer(min_value=0, max_value=200000, required=False)
    deadline = serializers.DateTimeField()
    urgency = serializers.ChoiceField(choices=Urgency.choices, required=False)
    items = ItemInput(many=True, required=False)

    def validate_deadline(self, parsed):
        # Python's ISO parser also accepts a date without a time.
        raw = self.initial_data['deadline']
        if not isinstance(raw, str) or not any(char in raw for char in 'Tt '):
            raise serializers.ValidationError('A deadline date and time are required.')
        return parsed

    def validate(self, data):
        raw = self.initial_data
        if data['category'] != Category.PRINT:
            try:
                validate_print_field_scope(data['category'], raw)
            except ValueError as exc:
                raise serializers.ValidationError(str(exc)) from exc
            return data

        pages = raw.get('print_pages')
        copies = raw.get('print_copies', 1)
        color = raw.get('print_color', 'bw')
        duplex = raw.get('print_duplex', True)
        paper = raw.get('print_paper', 'A4')
        try:
            price = estimate_print_price(pages, copies, color, duplex, paper)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

        # B's print order has one line per specification, priced per copy.
        per_copy = price // copies
        if price > 200000 or per_copy > 100000:
            raise serializers.ValidationError('Print amount exceeds the task budget or the unit-price limit.')
        if 'est_cost_cents' in data and data['est_cost_cents'] != price:
            raise serializers.ValidationError({'est_cost_cents': 'Print quote does not match the server price.'})
        line = dict(item_name=f'{paper} 文印', quantity=copies, unit_price_cents=per_copy)
        echoed = data.get('items')
        if echoed:
            if len(echoed) != 1 or any(echoed[0][key] != value for key, value in line.items()):
                raise serializers.ValidationError({'items': 'Print tasks only accept print items matching the spec and quote.'})
            if 'note' in echoed[0]:
                line['note'] = echoed[0]['note']
        data.update(print_pages=pages, print_copies=copies, print_color=color,
                    print_duplex=bool(duplex), print_paper=paper, print_price_cents=price,
                    est_cost_cents=price, items=[line])
        return data


class CancelInput(serializers.Serializer):
    reason = TextField(max_length=200)


def task_detail_data(task, viewer):
    fields = ('id', 'title', 'description', 'category', 'pickup_location', 'dropoff_location',
              'status', 'urgency', 'requester_id', 'runner_id', 'reward_cents', 'est_cost_cents',
              'deadline', 'accepted_at', 'created_at', 'completed_at', 'cancelled_at', 'cancel_reason',
              'version', 'print_pages', 'print_copies', 'print_color', 'print_paper', 'print_duplex',
              'print_price_cents')
    detail = {field: getattr(task, field) for field in fields}
    detail.update(
        pending_bids=task.bids.filter(status=BidStatus.PENDING).count(),
        minutes_left=round((task.deadline - timezone.now()).total_seconds() / 60),
        items=list(task.items.order_by('pk').values('id', 'item_name', 'quantity', 'unit_price_cents',
                                                    'line_total_cents', 'note')),
        timeline=list(task.logs.order_by('created_at', 'pk').values(
            'id', 'actor_id', 'from_status', 'to_status', 'note', 'created_at')),
    )
    own_bids = []
    if viewer.pk != task.requester_id:
        own_bid = task.bids.select_related('runner').filter(runner=viewer).first()
        if own_bid:
            own_bids.append({**BidSerializer(own_bid).data, 'task_id': task.pk})
    detail.update(detail_viewer_fields(
        task_id=task.pk, task=OrderState(task.status, task.requester_id, task.runner_id),
        viewer=Viewer(viewer.pk), contact_phone=task.contact_phone, bids=own_bids,
        has_review=Review.objects.filter(task=task).exists(),
    ))
    return detail
