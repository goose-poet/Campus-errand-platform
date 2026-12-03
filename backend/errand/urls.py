from django.urls import include, path

from .views import accounts, ops_views
from .views.orders import task_cancel, task_collection, task_mine, task_status
from .views.bids import bid_accept, task_bids, task_detail

urlpatterns = [
    path('tasks/<int:task_id>/disputes/', ops_views.dispute_create, name='dispute_create'),
    path('admin/disputes/<int:dispute_id>/resolve/', ops_views.admin_dispute_resolve, name='admin_dispute_resolve'),
    path('tasks/<int:task_id>/review/', ops_views.review_create, name='review_create'),
    path('admin/stats/', ops_views.admin_stats, name='admin_stats'),
    path('', include('errand.wallet_urls')),
    path('auth/register/', accounts.register, name='register'),
    path('auth/login/', accounts.login, name='login'),
    path('auth/logout/', accounts.logout, name='logout'),
    path('auth/me/', accounts.me, name='me'),
    path('tasks/', task_collection, name='task_create'),
    path('tasks/mine/', task_mine, name='task_mine'),
    path('tasks/<int:task_id>/status/', task_status, name='task_status'),
    path('tasks/<int:task_id>/cancel/', task_cancel, name='task_cancel'),
    path('tasks/<int:task_id>/', task_detail, name='task_detail'),
    path('tasks/<int:task_id>/bids/', task_bids, name='task_bids'),
    path('bids/<int:bid_id>/accept/', bid_accept, name='bid_accept'),
]
