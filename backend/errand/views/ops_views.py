"""Wallet endpoints F23–F25."""

from collections.abc import Mapping

from django.core.paginator import Paginator
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated, ParseError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView, set_rollback

from errand.exceptions import BusinessError
from errand.models import WalletTx
from errand.services import wallet_service

WALLET_TX_PAGE_SIZE = 20


class WalletView(APIView):
    authentication_classes = (TokenAuthentication,)
    permission_classes = (IsAuthenticated,)

    def handle_exception(self, exc):
        if isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
            exc = BusinessError('UNAUTHENTICATED', '请登录后再操作')
        elif isinstance(exc, ParseError):
            exc = BusinessError('VALIDATION_ERROR', '请求体不是有效的 JSON')

        if isinstance(exc, BusinessError):
            set_rollback()
            response = Response(exc.to_dict(), status=exc.http_status)
            response.exception = True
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
            raise BusinessError('VALIDATION_ERROR', '页码必须是正整数', {'page': '必须是正整数'})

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
            raise BusinessError('VALIDATION_ERROR', '请求体必须是 JSON 对象')
        return Response(wallet_service.topup(request.user, payload.get('amount_cents')))


wallet_summary = WalletSummaryView.as_view()
wallet_tx_list = WalletTransactionsView.as_view()
wallet_topup = WalletTopupView.as_view()
