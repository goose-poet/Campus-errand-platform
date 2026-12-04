from django.contrib.auth import authenticate
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from errand.models import User
from errand.serializers.user import LoginInput, RegistrationInput, UserSerializer
from errand.utils import BusinessError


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
            raise BusinessError('DUPLICATE', 'Username, email or phone is already taken.')
        user.save(force_insert=True)
        token = Token.objects.create(user=user)
    return Response({'user': UserSerializer(user).data, 'token': token.key}, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    form = LoginInput(data=request.data)
    form.is_valid(raise_exception=True)
    user = authenticate(request=request, **form.validated_data)
    if user is None:
        raise BusinessError('VALIDATION_ERROR', 'Incorrect username or password.')
    token, _ = Token.objects.get_or_create(user=user)
    return Response({'user': UserSerializer(user).data, 'token': token.key})


@api_view(['POST'])
def logout(request):
    request.auth.delete()
    return Response({'detail': 'Signed out.'})


@api_view(['GET'])
def me(request):
    return Response(UserSerializer(request.user).data)
