from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import CommonPasswordValidator
from django.db import transaction
from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from errand.models import User
from errand.utils import BusinessError


class TextField(serializers.CharField):
    """Require a JSON string, including for numeric-looking passwords and phones."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail('invalid')
        return super().to_internal_value(data)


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
            raise serializers.ValidationError('请使用 @my.cityu.edu.hk 学生邮箱。')
        return value.lower()


def user_data(user):
    return {
        'id': user.pk, 'username': user.username, 'role': user.role,
        'runner_status': user.runner_status, 'balance_cents': user.balance_cents,
        'credit_score': user.credit_score,
    }


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def register(request):
    form = RegistrationInput(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    user = User(username=data['username'], email=data['email'], phone=data.get('phone') or None)
    user.set_password(data['password'])

    # BEGIN IMMEDIATE on this project's SQLite database serializes the uniqueness
    # checks (including legacy mixed-case emails), account insert and token insert.
    with transaction.atomic():
        duplicate = Q(username=user.username) | Q(email__iexact=user.email)
        if user.phone:
            duplicate |= Q(phone=user.phone)
        if User.objects.filter(duplicate).exists():
            raise BusinessError('DUPLICATE', '用户名、邮箱或手机号已被使用。')
        user.save(force_insert=True)
        token = Token.objects.create(user=user)
    return Response({'user': user_data(user), 'token': token.key}, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    form = LoginInput(data=request.data)
    form.is_valid(raise_exception=True)
    user = authenticate(request=request, **form.validated_data)
    if user is None:
        raise BusinessError('VALIDATION_ERROR', '用户名或密码错误。')
    token, _ = Token.objects.get_or_create(user=user)
    return Response({'user': user_data(user), 'token': token.key})


@api_view(['POST'])
def logout(request):
    request.auth.delete()
    return Response({'detail': '已退出登录。'})


@api_view(['GET'])
def me(request):
    return Response(user_data(request.user))
