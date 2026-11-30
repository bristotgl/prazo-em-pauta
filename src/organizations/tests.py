from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse

from .access import ACTIVE_ORGANIZATION_SESSION_KEY, organization_access_required
from .models import Membership, Organization


class OrganizationAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.user = user_model.objects.create_user(username="member", email="member@example.test")
        EmailAddress.objects.create(
            user=cls.user, email=cls.user.email, primary=True, verified=True
        )

    def add_membership(self, name, role=Membership.Role.MEMBER):
        organization = Organization.objects.create(name=name)
        return Membership.objects.create(organization=organization, user=self.user, role=role)

    def workspace_url(self, organization):
        return reverse("organizations:workspace", kwargs={"organization_id": organization.pk})

    def test_verified_user_without_memberships_can_create_an_organization(self):
        self.client.force_login(self.user)
        create_url = reverse("organizations:create")
        self.assertRedirects(self.client.get(reverse("organizations:entry")), create_url)
        self.assertContains(self.client.get(create_url), "Criar organização")
        self.assertContains(self.client.post(create_url, {"name": "  "}), "Nome da organização")
        self.assertFalse(Organization.objects.exists())

        response = self.client.post(
            create_url, {"name": "Defensoria de Exemplo", "role": Membership.Role.MEMBER}
        )
        organization = Organization.objects.get(name="Defensoria de Exemplo")
        membership = Membership.objects.get(organization=organization, user=self.user)
        self.assertEqual(membership.role, Membership.Role.ADMINISTRATOR)
        self.assertRedirects(response, self.workspace_url(organization))

        response = self.client.get(self.workspace_url(organization))
        self.assertContains(response, "Administrador")
        self.assertNotContains(response, "Trocar organização")
        self.assertIn(create_url, response.content.decode())

    def test_switches_organization_and_its_role_through_the_selector(self):
        first = self.add_membership("Equipe A", Membership.Role.ADMINISTRATOR)
        second = self.add_membership("Equipe B")
        self.client.force_login(self.user)

        first_url = self.workspace_url(first.organization)
        second_url = self.workspace_url(second.organization)
        self.assertRedirects(self.client.get(reverse("organizations:entry")), first_url)
        page = self.client.get(first_url)
        self.assertContains(page, "Trocar organização")
        self.assertContains(page, second_url)
        self.assertContains(page, "Administrador")

        page = self.client.get(second_url)
        self.assertEqual(page.context["active_membership"], second)
        self.assertContains(page, "Membro")
        self.assertNotContains(page, "Administrador")
        self.assertRedirects(self.client.get(reverse("organizations:entry")), second_url)
        self.assertEqual(
            self.client.get(reverse("account_profile")).context["active_membership"], second
        )

    def test_organization_creation_rolls_back_if_membership_creation_fails(self):
        self.client.force_login(self.user)

        with patch.object(
            Membership.objects, "create", side_effect=RuntimeError("Membership unavailable")
        ):
            with self.assertRaisesMessage(RuntimeError, "Membership unavailable"):
                self.client.post(reverse("organizations:create"), {"name": "Equipe A"})

        self.assertFalse(Organization.objects.exists())

    def test_direct_link_without_membership_shows_application_page(self):
        active = self.add_membership("Equipe A")
        self.client.force_login(self.user)
        self.client.get(self.workspace_url(active.organization))

        other = Organization.objects.create(name="Equipe privada")
        response = self.client.get(self.workspace_url(other))
        self.assertContains(response, "Organização indisponível", status_code=404)
        self.assertNotContains(response, other.name, status_code=404)
        self.assertEqual(
            self.client.session[ACTIVE_ORGANIZATION_SESSION_KEY], str(active.organization_id)
        )

    def test_refresh_after_revocation_opens_another_accessible_organization(self):
        removed = self.add_membership("Equipe revogada")
        remaining = self.add_membership("Equipe disponível")
        self.client.force_login(self.user)
        removed_url = self.workspace_url(removed.organization)
        self.assertIn("no-store", self.client.get(removed_url).headers["Cache-Control"])

        removed.delete()
        response = self.client.get(removed_url, follow=True)

        self.assertRedirects(response, self.workspace_url(remaining.organization))
        self.assertContains(response, "Seu acesso a essa organização não está mais disponível.")
        self.assertNotContains(response, "Equipe revogada")
        self.assertContains(
            self.client.get(removed_url), "Organização indisponível", status_code=404
        )

    def test_unverified_account_cannot_create_or_open_an_organization(self):
        membership = self.add_membership("Equipe A")
        EmailAddress.objects.filter(user=self.user).update(verified=False)
        self.client.force_login(self.user)

        self.client.post(reverse("organizations:create"), {"name": "Equipe B"})
        self.assertFalse(Organization.objects.filter(name="Equipe B").exists())
        response = self.client.get(self.workspace_url(membership.organization))
        self.assertNotContains(response, membership.organization.name)

    def test_administrator_guard_checks_role_in_the_selected_organization(self):
        administrator = self.add_membership("Equipe A", Membership.Role.ADMINISTRATOR)
        member = self.add_membership("Equipe B")

        @organization_access_required(role=Membership.Role.ADMINISTRATOR)
        def administrative_view(request, membership):
            return HttpResponse(membership.organization.name)

        request = RequestFactory().get("/")
        request.user = self.user
        request.session = {}
        self.assertEqual(
            administrative_view(request, administrator.organization_id).status_code, 200
        )
        with self.assertRaises(PermissionDenied):
            administrative_view(request, member.organization_id)

        self.client.force_login(self.user)
        response = self.client.get(reverse("organizations:members", args=[member.organization_id]))
        self.assertContains(response, "Acesso restrito", status_code=403)
        self.assertTemplateUsed(response, "layouts/compact.html")
