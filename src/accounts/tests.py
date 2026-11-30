import re
from secrets import token_urlsafe

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountFlowTests(TestCase):
    email = "equipe@example.test"

    def setUp(self):
        cache.clear()
        self.password = token_urlsafe(24)

    def sign_up(self):
        response = self.client.post(
            reverse("account_signup"),
            {"email": self.email, "password1": self.password, "password2": self.password},
            follow=True,
        )
        self.assertContains(response, "Confirme seu e-mail")
        self.assertTrue(mail.outbox)
        self.assertEqual(mail.outbox[-1].to, [self.email])
        self.assertTrue(User.objects.get(email=self.email).password.startswith("argon2$argon2id$"))

    def latest_email_path(self):
        link = re.search(r"https?://testserver(/[^\s]+/)", mail.outbox[-1].body)
        self.assertIsNotNone(link)
        return link.group(1)

    def test_account_flow_from_signup_to_password_reset(self):
        self.sign_up()
        confirmation_path = self.latest_email_path()
        login_url = reverse("account_login")
        profile_url = reverse("account_profile")
        logout_url = reverse("account_logout")

        self.assertContains(self.client.get(confirmation_path), "Confirmar e-mail")
        self.assertFalse(EmailAddress.objects.get(email=self.email).verified)
        self.assertEqual(self.client.post(confirmation_path).status_code, 302)
        self.assertTrue(EmailAddress.objects.get(email=self.email).verified)

        response = self.client.post(login_url, {"login": self.email, "password": self.password})
        self.assertRedirects(
            response, reverse("organizations:entry"), fetch_redirect_response=False
        )
        profile = self.client.get(profile_url)
        self.assertContains(profile, self.email)
        self.assertIn("no-store", profile.headers["Cache-Control"])
        response = self.client.post(
            profile_url,
            {"display_name": "Maria de Souza", "email": "outro@example.test"},
            follow=True,
        )
        self.assertContains(response, "Nome de exibição atualizado.")
        self.assertEqual(User.objects.get(email=self.email).display_name, "Maria de Souza")

        self.client.get(logout_url)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.post(logout_url), reverse("home"))
        self.assertRedirects(self.client.get(profile_url), f"{login_url}?next={profile_url}")

        response = self.client.post(reverse("account_reset_password"), {"email": self.email})
        self.assertRedirects(response, reverse("account_reset_password_done"))
        self.assertContains(
            self.client.get(reverse("account_reset_password_done")), "Confira seu e-mail"
        )
        self.assertEqual(mail.outbox[-1].to, [self.email])
        reset_page = self.client.get(self.latest_email_path(), follow=True)
        self.assertContains(reset_page, 'name="action"')
        new_password = token_urlsafe(24)
        response = self.client.post(
            reset_page.wsgi_request.get_full_path(),
            {"password1": new_password, "password2": new_password},
        )
        self.assertRedirects(response, reverse("account_reset_password_from_key_done"))
        self.assertContains(
            self.client.get(reverse("account_reset_password_from_key_done")), "Senha atualizada"
        )
        self.assertTrue(User.objects.get(email=self.email).password.startswith("argon2$argon2id$"))
        self.client.post(login_url, {"login": self.email, "password": self.password})
        self.assertNotIn("_auth_user_id", self.client.session)
        response = self.client.post(login_url, {"login": self.email, "password": new_password})
        self.assertRedirects(
            response, reverse("organizations:entry"), fetch_redirect_response=False
        )

    def test_unverified_account_cannot_sign_in_or_edit_profile(self):
        self.sign_up()
        response = self.client.post(
            reverse("account_login"), {"login": self.email, "password": self.password}, follow=True
        )
        self.assertContains(response, "Confirme seu e-mail")
        self.assertNotIn("_auth_user_id", self.client.session)

        user = User.objects.get(email=self.email)
        self.client.force_login(user)
        self.client.post(reverse("account_profile"), {"display_name": "Nome não autorizado"})
        user.refresh_from_db()
        self.assertEqual(user.display_name, "")

    def test_login_form_rejects_oversized_requests_and_uploaded_files(self):
        url = reverse("account_login")
        oversized = self.client.post(
            url,
            data="login=" + "a" * settings.DATA_UPLOAD_MAX_MEMORY_SIZE,
            content_type="application/x-www-form-urlencoded",
        )
        self.assertEqual(oversized.status_code, 400)
        upload = self.client.post(url, {"upload": SimpleUploadedFile("file.txt", b"hello")})
        self.assertEqual(upload.status_code, 400)

    def test_successful_login_upgrades_an_existing_pbkdf2_hash(self):
        user = User.objects.create(
            username="equipe",
            email=self.email,
            password=make_password(self.password, hasher="pbkdf2_sha256"),
        )
        EmailAddress.objects.create(user=user, email=self.email, primary=True, verified=True)

        response = self.client.post(
            reverse("account_login"), {"login": self.email, "password": self.password}
        )

        self.assertRedirects(
            response, reverse("organizations:entry"), fetch_redirect_response=False
        )
        user.refresh_from_db()
        self.assertTrue(user.password.startswith("argon2$argon2id$"))
