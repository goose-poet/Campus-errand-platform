"""Registration, login and account responses."""
from django.contrib.auth.password_validation import CommonPasswordValidator
from rest_framework import serializers

from errand.models import User
from .fields import TextField


class LoginInput(serializers.Serializer):
    username = TextField(max_length=30)
    password = TextField(trim_whitespace=False)

    def validate_username(self, value):
        return User.normalize_username(value)


class RegistrationInput(serializers.Serializer):
    username = TextField(min_length=3, max_length=30)
    email = serializers.EmailField(max_length=254)
    password = TextField(min_length=8, trim_whitespace=False,
                         validators=[CommonPasswordValidator().validate])
    phone = TextField(required=False, allow_null=True, allow_blank=True, min_length=8, max_length=20)

    def validate_username(self, value):
        # Django normalizes usernames on creation. Validate the stored form too.
        field = User._meta.get_field('username')
        return field.clean(User.normalize_username(value), None)

    def validate_email(self, value):
        domain = value.rsplit('@', 1)[1]
        if not domain.isascii() or domain.lower() != 'my.cityu.edu.hk':
            raise serializers.ValidationError('Please use a @my.cityu.edu.hk student email.')
        return value.lower()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'role', 'runner_status', 'balance_cents', 'credit_score')
        read_only_fields = fields
