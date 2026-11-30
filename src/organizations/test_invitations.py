import re
from datetime import timedelta
from secrets import token_urlsafe
from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .invitations import INVITATION_LIFETIME, INVITATION_RATE_WINDOW, PENDING_INVITATION_SESSION_KEY
from .models import Invitation, Membership, Organization


class OrganizationInvitationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = token_urlsafe(24)
        cls.organization = Organization.objects.create(name="Equipe Alfa")
        cls.other_organization = Organization.objects.create(name="Equipe Beta")
        user_model = get_user_model()
        cls.admin = user_model.objects.create_user(username="admin", email="admin@example.test")
        cls.invited_user = user_model.objects.create_user(
            username="invitee", email="invitee@example.test", password=cls.password
        )
        for user in [cls.admin, cls.invited_user]:
            EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        cls.admin_membership = Membership.objects.create(
            organization=cls.organization, user=cls.admin, role=Membership.Role.ADMINISTRATOR
        )

    def setUp(self):
        cache.clear()
        self.client.force_login(self.admin)

    def organization_url(self, name, *args):
        return reverse(f"organizations:{name}", args=[self.organization.pk, *args])

    def latest_email_link(self):
        link = re.search(r"https?://testserver(/[^\s]+/)", mail.outbox[-1].body)
        self.assertIsNotNone(link)
        return link.group(1)

    def send_invitation(self, email):
        response = self.client.post(self.organization_url("send_invitation"), {"email": email})
        self.assertRedirects(response, self.organization_url("members"))
        self.assertEqual(mail.outbox[-1].to, [email.lower()])
        return self.latest_email_link()

    def test_existing_account_can_accept_once_with_its_verified_email(self):
        self.assertContains(
            self.client.get(self.organization_url("workspace")), "Membros e convites"
        )
        invitation_link = self.send_invitation(self.invited_user.email.upper())
        invitation = Invitation.objects.get()
        self.assertEqual(invitation.email, self.invited_user.email)
        self.assertLessEqual(invitation.expires_at - timezone.now(), INVITATION_LIFETIME)
        self.assertNotIn(invitation_link.split("/")[-2], invitation.token_digest)

        invitee = Client()
        page = invitee.get(invitation_link, follow=True)
        self.assertContains(page, 'name="login"')
        self.assertEqual(invitee.session[PENDING_INVITATION_SESSION_KEY], invitation.pk)
        accept_url = reverse("organizations:accept_invitation")
        page = invitee.post(
            reverse("account_login"),
            {"login": self.invited_user.email, "password": self.password, "next": accept_url},
            follow=True,
        )
        self.assertContains(page, "Aceitar convite")
        self.assertFalse(self.organization.memberships.filter(user=self.invited_user).exists())
        self.assertRedirects(invitee.post(accept_url), self.organization_url("workspace"))

        invitation.refresh_from_db()
        self.assertIsNotNone(invitation.accepted_at)
        self.assertEqual(self.organization.memberships.get(user=self.invited_user).role, "member")
        self.assertEqual(invitee.get(invitation_link).status_code, 404)
        self.assertEqual(invitee.post(accept_url).status_code, 404)

    def test_invitation_survives_signup_email_confirmation_and_login(self):
        email = "new-member@example.test"
        invitation_link = self.send_invitation(email)
        invitee = Client()
        invitee.get(invitation_link, follow=True)
        accept_url = reverse("organizations:accept_invitation")
        signup = invitee.post(
            reverse("account_signup"),
            {
                "email": email,
                "password1": self.password,
                "password2": self.password,
                "next": accept_url,
            },
            follow=True,
        )
        self.assertContains(signup, "Confirme seu e-mail")
        self.assertEqual(mail.outbox[-1].to, [email])
        confirmation_link = self.latest_email_link()
        self.assertFalse(self.organization.memberships.filter(user__email=email).exists())
        invitee.get(confirmation_link)
        self.assertEqual(invitee.post(confirmation_link).status_code, 302)

        page = invitee.post(
            reverse("account_login"), {"login": email, "password": self.password}, follow=True
        )
        self.assertContains(page, self.organization.name)
        self.assertContains(page, "Aceitar convite")
        self.assertRedirects(invitee.post(accept_url), self.organization_url("workspace"))
        self.assertTrue(self.organization.memberships.filter(user__email=email).exists())

    def test_wrong_verified_account_cannot_see_or_accept_invitation_details(self):
        invitation_link = self.send_invitation(self.invited_user.email)
        EmailAddress.objects.create(
            user=self.admin, email=self.invited_user.email, primary=False, verified=False
        )

        page = self.client.get(invitation_link, follow=True)
        self.assertContains(page, "Use o e-mail convidado", status_code=403)
        self.assertNotContains(page, self.invited_user.email, status_code=403)
        self.assertEqual(
            self.client.post(reverse("organizations:accept_invitation")).status_code, 404
        )
        self.assertIsNone(Invitation.objects.get().accepted_at)

    def test_expired_reissued_and_canceled_links_are_unusable(self):
        old_link = self.send_invitation(self.invited_user.email)
        expired = Invitation.objects.get()
        Invitation.objects.filter(pk=expired.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        self.assertContains(self.client.get(self.organization_url("members")), "Expirado")
        self.assertEqual(self.client.get(old_link).status_code, 404)

        new_link = self.send_invitation(self.invited_user.email)
        self.assertNotEqual(old_link, new_link)
        expired.refresh_from_db()
        self.assertIsNotNone(expired.canceled_at)
        new_invitation = self.organization.invitations.active().get()
        cancel = self.client.post(self.organization_url("cancel_invitation", new_invitation.pk))
        self.assertRedirects(cancel, self.organization_url("members"))
        self.assertEqual(self.client.get(new_link).status_code, 404)

    def test_accepting_an_invite_keeps_an_existing_membership_and_role(self):
        invitation_link = self.send_invitation(self.invited_user.email)
        membership = Membership.objects.create(
            organization=self.organization,
            user=self.invited_user,
            role=Membership.Role.ADMINISTRATOR,
        )
        invitee = Client()
        invitee.force_login(self.invited_user)
        invitee.get(invitation_link, follow=True)
        self.assertRedirects(
            invitee.post(reverse("organizations:accept_invitation")),
            self.organization_url("workspace"),
        )
        self.assertEqual(self.organization.memberships.get(user=self.invited_user), membership)
        membership.refresh_from_db()
        self.assertEqual(membership.role, Membership.Role.ADMINISTRATOR)

    def test_delivery_failure_leaves_invitation_available_to_reissue(self):
        with patch(
            "organizations.management_views.send_mail", side_effect=OSError("Delivery failed")
        ):
            response = self.client.post(
                self.organization_url("send_invitation"),
                {"email": self.invited_user.email},
                follow=True,
            )
        self.assertContains(response, "Falha no envio do e-mail")
        failed = self.organization.invitations.pending().get()
        self.send_invitation(self.invited_user.email)
        failed.refresh_from_db()
        self.assertIsNotNone(failed.canceled_at)

    @patch("organizations.invitations.INVITATION_RATE_LIMIT", 2)
    def test_invitation_quota_is_shared_across_the_senders_organizations(self):
        Membership.objects.create(
            organization=self.other_organization,
            user=self.admin,
            role=Membership.Role.ADMINISTRATOR,
        )
        self.send_invitation(self.invited_user.email)
        url = reverse("organizations:send_invitation", args=[self.other_organization.pk])
        self.assertEqual(self.client.post(url, {"email": self.invited_user.email}).status_code, 302)
        blocked = self.client.post(url, {"email": "blocked@example.test"})
        self.assertContains(blocked, "Limite de convites atingido", status_code=429)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(Invitation.objects.filter(sent_by=self.admin).count(), 2)

        Invitation.objects.update(created_at=timezone.now() - INVITATION_RATE_WINDOW)
        self.send_invitation("available@example.test")

    def test_invitation_email_does_not_include_user_supplied_organization_text(self):
        self.send_invitation(self.invited_user.email)
        self.assertNotIn(self.organization.name, mail.outbox[-1].body)
        self.assertIn("O nome da organização será exibido antes do aceite", mail.outbox[-1].body)

    def test_member_cannot_manage_invitations_or_members(self):
        membership = Membership.objects.create(
            organization=self.organization, user=self.invited_user
        )
        invitee = Client()
        invitee.force_login(self.invited_user)
        self.assertNotContains(
            invitee.get(self.organization_url("workspace")), "Membros e convites"
        )
        self.assertEqual(invitee.get(self.organization_url("members")).status_code, 403)
        self.assertEqual(invitee.post(self.organization_url("send_invitation")).status_code, 403)
        self.assertEqual(
            invitee.post(
                self.organization_url("change_role", membership.pk), {"role": "administrator"}
            ).status_code,
            403,
        )
        self.assertEqual(
            invitee.post(self.organization_url("revoke_membership", membership.pk)).status_code, 403
        )

    def test_administrator_cannot_change_membership_or_invite_from_another_organization(self):
        other_membership = Membership.objects.create(
            organization=self.other_organization, user=self.invited_user
        )
        self.client.post(
            reverse("organizations:send_invitation", args=[self.other_organization.pk]),
            {"email": "third@example.test"},
        )
        self.assertFalse(self.other_organization.invitations.exists())
        self.assertEqual(
            self.client.post(
                self.organization_url("revoke_membership", other_membership.pk)
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                self.organization_url("change_role", other_membership.pk), {"role": "administrator"}
            ).status_code,
            404,
        )
        self.assertTrue(self.other_organization.memberships.filter(pk=other_membership.pk).exists())

    def test_administrator_cannot_change_or_revoke_own_membership(self):
        members_url = self.organization_url("members")
        role_url = self.organization_url("change_role", self.admin_membership.pk)
        revoke_url = self.organization_url("revoke_membership", self.admin_membership.pk)

        for has_other_administrator in (False, True):
            with self.subTest(has_other_administrator=has_other_administrator):
                if has_other_administrator:
                    Membership.objects.create(
                        organization=self.organization,
                        user=self.invited_user,
                        role=Membership.Role.ADMINISTRATOR,
                    )
                page = self.client.get(members_url)
                self.assertNotContains(page, role_url)
                self.assertNotContains(page, revoke_url)
                self.assertContains(page, "(você)")
                self.assertContains(
                    self.client.post(role_url, {"role": "member"}, follow=True),
                    "Somente outro administrador pode alterar seu perfil.",
                )
                self.assertContains(
                    self.client.post(revoke_url, follow=True),
                    "Somente outro administrador pode revogar seu acesso.",
                )
                self.admin_membership.refresh_from_db()
                self.assertEqual(self.admin_membership.role, Membership.Role.ADMINISTRATOR)

    def test_another_administrator_can_change_and_revoke_a_membership(self):
        Membership.objects.create(
            organization=self.organization,
            user=self.invited_user,
            role=Membership.Role.ADMINISTRATOR,
        )
        other_admin = Client()
        other_admin.force_login(self.invited_user)
        members_url = self.organization_url("members")
        role_url = self.organization_url("change_role", self.admin_membership.pk)
        revoke_url = self.organization_url("revoke_membership", self.admin_membership.pk)
        page = other_admin.get(members_url)
        self.assertContains(page, role_url)
        self.assertContains(page, revoke_url)

        self.assertRedirects(other_admin.post(role_url, {"role": "member"}), members_url)
        self.admin_membership.refresh_from_db()
        self.assertEqual(self.admin_membership.role, Membership.Role.MEMBER)
        self.assertRedirects(other_admin.post(revoke_url), members_url)
        self.assertFalse(self.organization.memberships.filter(user=self.admin).exists())

    def test_revoking_a_membership_blocks_access_on_next_request(self):
        member = Membership.objects.create(organization=self.organization, user=self.invited_user)

        member_client = Client()
        member_client.force_login(self.invited_user)
        workspace = self.organization_url("workspace")
        self.assertEqual(member_client.get(workspace).status_code, 200)
        self.assertRedirects(
            self.client.post(self.organization_url("revoke_membership", member.pk)),
            self.organization_url("members"),
        )
        response = member_client.get(workspace, follow=True)
        self.assertRedirects(response, reverse("organizations:create"))
        self.assertContains(response, "Seu acesso a essa organização não está mais disponível.")
        self.assertNotContains(response, self.organization.name)
