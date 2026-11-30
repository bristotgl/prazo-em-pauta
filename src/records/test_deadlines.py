from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from organizations.models import Membership, Organization

from .deadlines import DeadlineState, with_deadline_state
from .models import Record


class DeadlineIndicatorTests(TestCase):
    today = date(2026, 12, 1)

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(name="Equipe Alfa")
        cls.user = get_user_model().objects.create_user(
            username="member", email="member@example.test"
        )
        EmailAddress.objects.create(
            user=cls.user, email=cls.user.email, primary=True, verified=True
        )
        Membership.objects.create(organization=cls.organization, user=cls.user)

    def setUp(self):
        self.client.force_login(self.user)

    def make_record(self, due_on, status=Record.Status.AWAITING_RESPONSE):
        return Record.objects.create(
            organization=self.organization,
            document_type=Record.DocumentType.OFFICIAL_LETTER,
            document_number="007/2026",
            recipient="Secretaria de Educação",
            sent_on=date(2026, 11, 29),
            due_on=due_on,
            status=status,
            created_by=self.user,
            updated_by=self.user,
        )

    def detail_url(self, record):
        return reverse("organizations:records:detail", args=[self.organization.pk, record.pk])

    def test_deadline_annotation_can_be_filtered_by_all_states(self):
        expected = {}
        for days, state in (
            (None, DeadlineState.UNSET),
            (-1, DeadlineState.OVERDUE),
            (0, DeadlineState.DUE_TODAY),
            (1, DeadlineState.UPCOMING),
            (7, DeadlineState.UPCOMING),
            (8, DeadlineState.FUTURE),
        ):
            due_on = None if days is None else self.today + timedelta(days=days)
            expected[self.make_record(due_on).pk] = state
        responded = self.make_record(self.today, Record.Status.RESPONDED)

        records = with_deadline_state(self.organization.records.all(), today=self.today)
        self.assertEqual(
            dict(records.values_list("pk", "deadline_state")), {**expected, responded.pk: None}
        )
        self.assertSetEqual(
            set(records.filter(deadline_state=DeadlineState.UPCOMING).values_list("pk", flat=True)),
            {pk for pk, state in expected.items() if state == DeadlineState.UPCOMING},
        )

    def test_deadline_changes_at_midnight_in_sao_paulo_without_changing_status(self):
        record = self.make_record(self.today)
        url = self.detail_url(record)
        with patch(
            "django.utils.timezone.now", return_value=datetime(2026, 12, 2, 2, 59, tzinfo=UTC)
        ):
            page = self.client.get(url)
        self.assertContains(page, "Vence hoje")
        self.assertContains(page, "bg-warning-subtle")

        with patch(
            "django.utils.timezone.now", return_value=datetime(2026, 12, 2, 3, 0, tzinfo=UTC)
        ):
            page = self.client.get(url)
        self.assertContains(page, "Vencido há 1 dia")
        self.assertContains(page, "bg-danger-subtle")
        self.assertContains(page, "Aguardando resposta")
        record.refresh_from_db()
        self.assertEqual(record.status, Record.Status.AWAITING_RESPONSE)

    def test_marking_as_responded_hides_deadline_indicator_in_detail_and_workspace(self):
        record = self.make_record(self.today - timedelta(days=3))
        workspace = reverse("organizations:workspace", args=[self.organization.pk])
        detail = self.detail_url(record)
        with patch("django.utils.timezone.localdate", return_value=self.today):
            for url in (workspace, detail):
                page = self.client.get(url)
                self.assertContains(page, "Aguardando resposta")
                self.assertContains(page, 'aria-hidden="true">◷')
                self.assertContains(page, "Vencido há 3 dias")

            edit = reverse("organizations:records:edit", args=[self.organization.pk, record.pk])
            response = self.client.post(
                edit,
                {
                    "document_type": record.document_type,
                    "document_number": record.document_number,
                    "recipient": record.recipient,
                    "sent_on": record.sent_on.isoformat(),
                    "due_on": record.due_on.isoformat(),
                    "status": Record.Status.RESPONDED,
                    "version": record.version,
                },
            )
            self.assertRedirects(response, detail)
            for url in (workspace, detail):
                page = self.client.get(url)
                self.assertContains(page, "Respondido")
                self.assertContains(page, "record-status-responded")
                self.assertNotContains(page, "Vencido há 3 dias")

    def test_future_deadline_labels_use_the_expected_styles(self):
        for days, label, style in (
            (None, "Prazo a definir", "bg-secondary-subtle"),
            (1, "Falta 1 dia", "bg-warning-subtle"),
            (7, "Faltam 7 dias", "bg-warning-subtle"),
            (8, "Faltam 8 dias", "bg-secondary-subtle"),
        ):
            with (
                self.subTest(days=days),
                patch("django.utils.timezone.localdate", return_value=self.today),
            ):
                record = self.make_record(
                    None if days is None else self.today + timedelta(days=days)
                )
                page = self.client.get(self.detail_url(record))
                self.assertContains(page, label)
                self.assertContains(page, style)
