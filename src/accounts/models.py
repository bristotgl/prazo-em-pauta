from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    display_name = models.CharField("nome de exibição", max_length=150, blank=True)


def account_display(user):
    return user.display_name or user.email
