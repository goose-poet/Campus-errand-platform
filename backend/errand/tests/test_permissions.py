from itertools import product
from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.test import SimpleTestCase

from errand.models import Role, RunnerStatus, Task, User
from errand.permissions import IsAdmin, IsApprovedRunner, IsRequester, IsRunner


class TaskPermissionTests(SimpleTestCase):
    def test_role_and_task_relationship_matrix(self):
        for role, status, assigned in product(Role.values, RunnerStatus.values, (None, 2)):
            task = Task(requester_id=1, runner_id=assigned)
            for identity in (1, 2, 3):
                user = User(pk=identity, role=role, runner_status=status)
                request = SimpleNamespace(user=user)
                checks = (
                    (IsApprovedRunner(), status == RunnerStatus.APPROVED,
                     status == RunnerStatus.APPROVED),
                    (IsAdmin(), role == Role.ADMIN, role == Role.ADMIN),
                    (IsRequester(), True, identity == 1),
                    (IsRunner(), True, identity == assigned),
                )
                for permission, allowed, object_allowed in checks:
                    with self.subTest(role=role, status=status, assigned=assigned,
                                      viewer=identity, permission=type(permission).__name__):
                        self.assertEqual(permission.has_permission(request, None), allowed)
                        self.assertEqual(permission.has_object_permission(request, None, task),
                                         object_allowed)

    def test_anonymous_denied_for_every_permission(self):
        request = SimpleNamespace(user=AnonymousUser())
        task = Task(requester_id=1, runner_id=None)
        for permission in (IsApprovedRunner(), IsRequester(), IsRunner(), IsAdmin()):
            with self.subTest(permission=type(permission).__name__):
                self.assertFalse(permission.has_permission(request, None))
                self.assertFalse(permission.has_object_permission(request, None, task))

    def test_django_staff_and_superuser_flags_do_not_grant_platform_admin(self):
        request = SimpleNamespace(user=User(pk=3, role=Role.MEMBER,
                                            is_staff=True, is_superuser=True))
        self.assertFalse(IsAdmin().has_permission(request, None))
