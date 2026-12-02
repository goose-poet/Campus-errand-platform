"""DRF permissions for platform accounts and their relationship to a Task."""
from rest_framework.permissions import IsAuthenticated

from errand.models import Role, RunnerStatus


class _AccountPermission(IsAuthenticated):
    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class IsApprovedRunner(_AccountPermission):
    def has_permission(self, request, view):
        return (super().has_permission(request, view)
                and request.user.runner_status == RunnerStatus.APPROVED)


class IsAdmin(_AccountPermission):
    def has_permission(self, request, view):
        return (super().has_permission(request, view)
                and request.user.role == Role.ADMIN)


def is_requester(user, task):
    return (user.is_authenticated and user.pk is not None
            and user.pk == task.requester_id)


class IsRequester(IsAuthenticated):
    def has_object_permission(self, request, view, obj):
        return is_requester(request.user, obj)


class IsRunner(IsAuthenticated):
    def has_object_permission(self, request, view, obj):
        return (request.user.is_authenticated and obj.runner_id is not None
                and request.user.pk == obj.runner_id)
