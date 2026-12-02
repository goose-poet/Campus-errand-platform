from rest_framework import serializers


class TextField(serializers.CharField):
    """Require a JSON string, including for numeric-looking passwords and phones."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail('invalid')
        return super().to_internal_value(data)
