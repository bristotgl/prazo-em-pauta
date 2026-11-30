from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import connections
from django.http import Http404
from django.test import TransactionTestCase

from .memberships import update_membership
from .models import Membership, Organization


class ConcurrentMembershipTests(TransactionTestCase):
    def test_concurrent_demotions_preserve_one_administrator(self):
        self.assert_competing_changes_leave_an_administrator(role=Membership.Role.MEMBER)

    def test_concurrent_revocations_preserve_one_administrator(self):
        self.assert_competing_changes_leave_an_administrator(role=None)

    def assert_competing_changes_leave_an_administrator(self, *, role):
        organization = Organization.objects.create(name="Equipe Alfa")
        administrators = [
            Membership.objects.create(
                organization=organization,
                user=get_user_model().objects.create_user(username=name),
                role=Membership.Role.ADMINISTRATOR,
            )
            for name in ("first-admin", "second-admin")
        ]
        barrier = Barrier(2, timeout=10)

        def update_other(administrator, target):
            try:
                barrier.wait()
                update_membership(administrator, target.pk, role=role)
                return "updated"
            except (PermissionDenied, Http404):
                return "blocked"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(update_other, administrators, reversed(administrators), timeout=15)
            )

        self.assertCountEqual(results, ["updated", "blocked"])
        self.assertEqual(
            organization.memberships.filter(role=Membership.Role.ADMINISTRATOR).count(), 1
        )
