from io import StringIO

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from organizations.models import Membership, Organization

from .models import DeadlineChange, Record


class SeedDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin_a = users.create_user(username="demo-a", email="demo-a@example.test")
        cls.admin_b = users.create_user(username="demo-b", email="demo-b@example.test")
        for user in (cls.admin_a, cls.admin_b):
            EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)

    def seed(self):
        call_command(
            "seed_demo",
            admin_a=self.admin_a.email,
            admin_b=self.admin_b.email,
            stdout=StringIO(),
        )

    def test_seeded_organizations_are_isolated_and_reruns_keep_existing_data(self):
        self.seed()
        memberships = {
            membership.user_id: membership
            for membership in Membership.objects.select_related("organization")
        }
        membership_a = memberships[self.admin_a.pk]
        membership_b = memberships[self.admin_b.pk]
        self.assertNotEqual(membership_a.organization_id, membership_b.organization_id)
        self.assertEqual(membership_a.role, Membership.Role.ADMINISTRATOR)
        self.assertEqual(membership_b.role, Membership.Role.ADMINISTRATOR)
        for membership in (membership_a, membership_b):
            self.assertEqual(membership.organization.records.count(), 27)
            self.assertEqual(
                DeadlineChange.objects.filter(record__organization=membership.organization).count(),
                1,
            )

        self.client.force_login(self.admin_a)
        workspace = reverse("organizations:workspace", args=[membership_a.organization_id])
        self.assertContains(self.client.get(workspace), "DEMO-A-001")
        export = reverse("organizations:records:export_csv", args=[membership_b.organization_id])
        self.assertEqual(self.client.get(export).status_code, 404)

        record = Record.objects.get(document_number="DEMO-A-001")
        record.recipient = "Destinatário alterado para teste"
        record.save(update_fields=["recipient"])
        self.seed()
        record.refresh_from_db()
        self.assertEqual(record.recipient, "Destinatário alterado para teste")
        self.assertEqual(Organization.objects.count(), 2)
        self.assertEqual(Record.objects.count(), 54)

    def test_seed_requires_two_distinct_verified_accounts(self):
        with self.assertRaisesMessage(CommandError, "Choose two distinct verified accounts."):
            call_command("seed_demo", admin_a=self.admin_a.email, admin_b=self.admin_a.email)
        EmailAddress.objects.filter(user=self.admin_b).update(verified=False)
        with self.assertRaisesMessage(
            CommandError, "Expected exactly one active, verified account"
        ):
            self.seed()
        self.assertFalse(Organization.objects.exists())
