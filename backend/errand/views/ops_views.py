"""Wallet, dispute, review and admin endpoints."""

from collections.abc import Mapping

from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from django.core.paginator import Paginator
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated, ParseError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from errand.utils import BusinessError
from errand.models import DISPUTE_IN_FLIGHT, Dispute, WalletTx
from errand.permissions import IsAdmin
from errand.selectors.metrics import admin_metrics
from errand.serializers.operations import DisputeOutput, OpenDisputeInput, ResolveInput, ReviewInput, StatsQuery
from errand.services.dispute_service import open_dispute, resolve_dispute
from errand.services.review_service import submit_review
from errand.services import wallet_service

WALLET_TX_PAGE_SIZE = 20


class WalletView(APIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (IsAuthenticated,)

    def handle_exception(self, exc):
        if isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
            exc = BusinessError('UNAUTHENTICATED', 'Please sign in first')
        elif isinstance(exc, ParseError):
            exc = BusinessError('VALIDATION_ERROR', 'Request body is not valid JSON')

        if isinstance(exc, BusinessError):
            response = super().handle_exception(exc)
            if exc.code == 'UNAUTHENTICATED':
                response['WWW-Authenticate'] = self.get_authenticate_header(self.request)
            return response
        return super().handle_exception(exc)


class WalletSummaryView(WalletView):
    def get(self, request):
        return Response(wallet_service.summary(request.user))


class WalletTransactionsView(WalletView):
    def get(self, request):
        page_value = request.query_params.get('page', '1')
        try:
            page_number = int(page_value)
        except ValueError:
            page_number = 0
        if page_number < 1:
            raise BusinessError('VALIDATION_ERROR', 'Page must be a positive integer', {'page': 'must be a positive integer'})

        transactions = WalletTx.objects.filter(user_id=request.user.pk)
        kind = request.query_params.get('kind')
        if kind:
            transactions = transactions.filter(kind=kind)
        rows = transactions.order_by('-created_at', '-pk').values(
            'id', 'task_id', 'kind', 'amount_cents', 'balance_after_cents', 'created_at'
        )

        paginator = Paginator(rows, WALLET_TX_PAGE_SIZE)
        page = paginator.get_page(page_number)
        return Response(
            {
                'count': paginator.count,
                'page': page.number,
                'page_size': paginator.per_page,
                'results': list(page),
            }
        )


class WalletTopupView(WalletView):
    parser_classes = (JSONParser,)

    def post(self, request):
        payload = request.data
        if not isinstance(payload, Mapping):
            raise BusinessError('VALIDATION_ERROR', 'Request body must be a JSON object')
        return Response(wallet_service.topup(request.user, payload.get('amount_cents')))


wallet_summary = WalletSummaryView.as_view()
wallet_tx_list = WalletTransactionsView.as_view()
wallet_topup = WalletTopupView.as_view()


@api_view(['POST'])
def dispute_create(request, task_id):
    form = OpenDisputeInput(data=request.data)
    form.is_valid(raise_exception=True)
    dispute = open_dispute(request.user, task_id, **form.validated_data)
    return Response(DisputeOutput(dispute).data, status=201)


@api_view(['POST'])
@permission_classes([IsAdmin])
def admin_dispute_resolve(request, dispute_id):
    form = ResolveInput(data=request.data)
    form.is_valid(raise_exception=True)
    dispute, funds = resolve_dispute(request.user, dispute_id, **form.validated_data)
    return Response({**DisputeOutput(dispute).data, 'funds': funds})


@api_view(['POST'])
def review_create(request, task_id):
    form = ReviewInput(data=request.data)
    form.is_valid(raise_exception=True)
    review = submit_review(request.user, task_id, **form.validated_data)
    return Response({'id': review.pk, 'task_id': task_id, 'reviewer_id': review.reviewer_id,
                     'reviewee_id': review.reviewee_id, 'rating': review.rating,
                     'tags': form.validated_data.get('tags', []), 'comment': review.comment,
                     'created_at': review.created_at}, status=201)


@api_view(['GET'])
@permission_classes([IsAdmin])
@transaction.atomic
def admin_stats(request):
    form = StatsQuery(data=request.query_params)
    form.is_valid(raise_exception=True)
    stats = admin_metrics(form.validated_data['days'])
    pending = Dispute.objects.filter(status__in=DISPUTE_IN_FLIGHT).select_related('task').order_by('created_at', 'pk')
    return Response({**stats, 'disputes': DisputeOutput(pending, many=True).data})
