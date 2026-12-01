"""Wallet routes relative to the project's /api/ prefix."""

from django.urls import path

from errand.views.ops_views import wallet_summary, wallet_topup, wallet_tx_list

urlpatterns = [
    path('wallet/', wallet_summary, name='wallet_summary'),
    path('wallet/transactions/', wallet_tx_list, name='wallet_tx_list'),
    path('wallet/topup/', wallet_topup, name='wallet_topup'),
]
