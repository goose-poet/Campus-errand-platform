"""Validate the F09 and F11 JSON bodies before opening the write transaction."""
from rest_framework import serializers

from errand.models import Category, Urgency
from errand.services.rules import estimate_print_price, validate_print_field_scope


class Text(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail('invalid')
        return super().to_internal_value(data)


class Integer(serializers.IntegerField):
    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail('invalid')
        return super().to_internal_value(data)


class ItemInput(serializers.Serializer):
    item_name = Text(max_length=120)
    quantity = Integer(min_value=1, max_value=99)
    unit_price_cents = Integer(min_value=0, max_value=100000)
    note = Text(max_length=200, required=False, allow_null=True, allow_blank=True)


class CreateInput(serializers.Serializer):
    title = Text(min_length=2, max_length=120)
    category = serializers.ChoiceField(choices=Category.choices)
    pickup_location = Text(max_length=120)
    dropoff_location = Text(max_length=120)
    description = Text(required=False, allow_null=True, allow_blank=True)
    contact_phone = Text(min_length=8, max_length=20, required=False, allow_null=True)
    reward_cents = Integer(min_value=100, max_value=50000)
    est_cost_cents = Integer(min_value=0, max_value=200000, required=False)
    deadline = serializers.DateTimeField()
    urgency = serializers.ChoiceField(choices=Urgency.choices, required=False)
    items = ItemInput(many=True, required=False)

    def validate_deadline(self, parsed):
        # Python's ISO parser also accepts a date without a time.
        raw = self.initial_data['deadline']
        if not isinstance(raw, str) or not any(char in raw for char in 'Tt '):
            raise serializers.ValidationError('须提供截止日期与时间。')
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
            raise serializers.ValidationError('文印金额超出订单预算或明细单价上限。')
        if 'est_cost_cents' in data and data['est_cost_cents'] != price:
            raise serializers.ValidationError({'est_cost_cents': '与服务器文印报价不一致。'})
        line = dict(item_name=f'{paper} 文印', quantity=copies, unit_price_cents=per_copy)
        echoed = data.get('items')
        if echoed:
            if len(echoed) != 1 or any(echoed[0][key] != value for key, value in line.items()):
                raise serializers.ValidationError({'items': '文印订单只接受与规格和报价一致的文印明细。'})
            if 'note' in echoed[0]:
                line['note'] = echoed[0]['note']
        data.update(print_pages=pages, print_copies=copies, print_color=color,
                    print_duplex=bool(duplex), print_paper=paper, print_price_cents=price,
                    est_cost_cents=price, items=[line])
        return data


class CancelInput(serializers.Serializer):
    reason = Text(max_length=200)
