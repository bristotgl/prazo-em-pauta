import re
from datetime import date, timedelta
from html import unescape
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from organizations.access import lock_member_organization
from organizations.models import Membership, Organization

from .deadlines import DeadlineState
from .models import Record, SavedView


class SavedViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(name="Equipe Alfa")
        cls.other_organization = Organization.objects.create(name="Equipe Beta")
        user_model = get_user_model()
        cls.owner = user_model.objects.create_user(username="owner", email="owner@example.test")
        cls.other_user = user_model.objects.create_user(
            username="other", email="other@example.test"
        )
        for user in (cls.owner, cls.other_user):
            EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        Membership.objects.create(organization=cls.organization, user=cls.owner)
        Membership.objects.create(organization=cls.other_organization, user=cls.owner)
        Membership.objects.create(
            organization=cls.organization, user=cls.other_user, role=Membership.Role.ADMINISTRATOR
        )

    def setUp(self):
        self.client.force_login(self.owner)
        self.workspace = reverse("organizations:workspace", args=[self.organization.pk])

    def action_url(self, action, saved_view=None, *, organization=None):
        args = [(organization or self.organization).pk]
        if saved_view is not None:
            args.append(saved_view.pk)
        return reverse(f"organizations:records:{action}_saved_view", args=args)

    def saved_view(self, **filters):
        return SavedView.objects.create(
            organization=self.organization, owner=self.owner, name="Minha consulta", filters=filters
        )

    def record(self, number, due_on=None):
        return Record.objects.create(
            organization=self.organization,
            document_type=Record.DocumentType.OFFICIAL_LETTER,
            document_number=number,
            recipient="Secretaria Exemplo",
            sent_on=date(2026, 11, 28),
            due_on=due_on,
            created_by=self.owner,
            updated_by=self.owner,
        )

    def test_creates_a_named_view_and_applies_filters_and_order_on_page_one(self):
        first_match = self.record("OF-32A", due_on=date(2026, 12, 1))
        newest_match = self.record("OF-32B", due_on=date(2026, 12, 10))
        self.record("OF-70")
        response = self.client.post(
            self.action_url("create"),
            {
                "name": " Ofícios da secretaria ",
                "search": "32",
                "status": "active",
                "order": "newest_sent",
                "page_size": 50,
                "page": 3,
                "owner": self.other_user.pk,
            },
        )
        saved = SavedView.objects.get()
        self.assertEqual(saved.owner, self.owner)
        self.assertEqual(saved.organization, self.organization)
        self.assertEqual(saved.name, "Ofícios da secretaria")
        self.assertEqual(
            saved.filters, {"search": "32", "status": "active", "order": "newest_sent"}
        )
        self.assertRedirects(response, f"{self.workspace}?view={saved.pk}")

        page = self.client.get(self.workspace, {"view": saved.pk})
        self.assertEqual(page.context["selected_view"], saved)
        self.assertEqual(page.context["page"].number, 1)
        self.assertEqual(list(page.context["page"].object_list), [newest_match, first_match])
        detail_url = reverse(
            "organizations:records:detail", args=[self.organization.pk, newest_match.pk]
        )
        self.assertContains(page, f"{detail_url}?view={saved.pk}")
        self.assertContains(page, "Atualizar filtros desta visualização")
        self.assertContains(page, 'name="view"')
        self.assertIsNone(self.client.get(self.workspace).context["selected_view"])

    def test_updates_filters_renames_and_deletes_the_selected_view(self):
        saved = self.saved_view(search="32", order="newest_sent")
        current_query = {"view": saved.pk, "search": "", "order": "due_on"}
        page = self.client.get(self.workspace, current_query)
        response = self.client.post(
            self.action_url("update", saved), page.context["current_filters"]
        )
        self.assertRedirects(response, f"{self.workspace}?view={saved.pk}")
        saved.refresh_from_db()
        self.assertEqual(saved.filters, {"status": "active", "order": "due_on"})

        self.assertRedirects(
            self.client.post(self.action_url("rename", saved), {"name": "Prazos por vencimento"}),
            f"{self.workspace}?view={saved.pk}",
        )
        saved.refresh_from_db()
        self.assertEqual(saved.name, "Prazos por vencimento")
        self.assertEqual(saved.filters["order"], "due_on")

        self.assertEqual(self.client.get(self.action_url("delete", saved)).status_code, 405)
        self.assertRedirects(self.client.post(self.action_url("delete", saved)), self.workspace)
        self.assertFalse(SavedView.objects.filter(pk=saved.pk).exists())
        self.assertContains(
            self.client.get(self.workspace, {"view": saved.pk}),
            "Visualização indisponível",
            status_code=404,
        )

    def test_saved_deadline_filter_is_evaluated_again_on_the_next_day(self):
        start = date(2026, 11, 30)
        tomorrow = self.record("AMANHA", due_on=start + timedelta(days=1))
        eighth_day = self.record("OITAVO", due_on=start + timedelta(days=8))
        saved = self.saved_view(deadline=DeadlineState.UPCOMING)
        with patch("django.utils.timezone.localdate", return_value=start):
            first_page = self.client.get(self.workspace, {"view": saved.pk}).context["page"]
            self.assertEqual(list(first_page.object_list), [tomorrow])
        with patch("django.utils.timezone.localdate", return_value=start + timedelta(days=1)):
            later_page = self.client.get(self.workspace, {"view": saved.pk}).context["page"]
            self.assertEqual(list(later_page.object_list), [eighth_day])

    def test_only_the_owner_can_open_or_modify_a_view_in_the_original_organization(self):
        saved = self.saved_view(search="private-record-reference")
        other_user = Client()
        other_user.force_login(self.other_user)
        other_workspace = reverse("organizations:workspace", args=[self.other_organization.pk])
        for client, workspace, organization in (
            (other_user, self.workspace, self.organization),
            (self.client, other_workspace, self.other_organization),
        ):
            self.assertNotContains(client.get(workspace), saved.name)
            unauthorized = client.get(workspace, {"view": saved.pk})
            self.assertNotContains(unauthorized, saved.name, status_code=404)
            self.assertNotContains(unauthorized, saved.filters["search"], status_code=404)
            for action in ("update", "rename", "delete"):
                response = client.post(
                    self.action_url(action, saved, organization=organization),
                    {"name": "Alteração", "search": "outro"},
                )
                self.assertEqual(response.status_code, 404)
        saved.refresh_from_db()
        self.assertEqual(saved.name, "Minha consulta")
        self.assertEqual(saved.filters, {"search": "private-record-reference"})

    def test_mutation_rechecks_access_after_the_initial_membership_guard(self):
        saved = self.saved_view()

        def revoke_before_lock(user, organization_id):
            Membership.objects.filter(user=user, organization_id=organization_id).delete()
            return lock_member_organization(user, organization_id)

        with patch("records.saved_view_views.lock_member_organization", revoke_before_lock):
            response = self.client.post(self.action_url("rename", saved), {"name": "Alteração"})

        self.assertEqual(response.status_code, 404)
        saved.refresh_from_db()
        self.assertEqual(saved.name, "Minha consulta")

    def test_invalid_and_duplicate_names_keep_existing_views(self):
        existing = self.saved_view(search="32")
        for data in (
            {"name": "   "},
            {"name": existing.name, "search": "70"},
            {"name": "Novo", "order": "invalid"},
        ):
            self.assertRedirects(self.client.post(self.action_url("create"), data), self.workspace)
        self.assertEqual(SavedView.objects.count(), 1)
        existing.refresh_from_db()
        self.assertEqual(existing.filters, {"search": "32"})

    def test_dashboard_card_discards_saved_filters_and_preserves_the_applied_order(self):
        now = date(2026, 11, 30)
        record = self.record("VENCIDO", due_on=now - timedelta(days=1))
        saved = self.saved_view(search="OUTRO", order="due_on")
        with patch("django.utils.timezone.localdate", return_value=now):
            page = self.client.get(self.workspace, {"view": saved.pk, "page_size": 50})
            self.assertEqual(page.context["page"].paginator.count, 0)
            link = re.search(r'href="(\?[^"\s]*deadline=overdue[^"\s]*)"', page.content.decode())
            self.assertIsNotNone(link)
            query = unescape(link.group(1))
            self.assertEqual(
                parse_qs(urlsplit(query).query),
                {
                    "deadline": ["overdue"],
                    "order": ["due_on"],
                    "page_size": ["50"],
                    "status": ["awaiting_response"],
                },
            )
            filtered = self.client.get(self.workspace + query)
        self.assertIsNone(filtered.context["selected_view"])
        self.assertEqual(list(filtered.context["page"].object_list), [record])
