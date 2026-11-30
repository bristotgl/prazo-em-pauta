from django import forms

from .models import Membership, Organization


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ["name"]
        widgets = {"name": forms.TextInput(attrs={"autocomplete": "organization"})}


class InvitationForm(forms.Form):
    email = forms.EmailField(
        label="E-mail da pessoa convidada",
        max_length=320,
        widget=forms.EmailInput(attrs={"autocomplete": "off", "class": "form-control"}),
    )

    def clean_email(self):
        return self.cleaned_data["email"].lower()


class MembershipRoleForm(forms.Form):
    role = forms.ChoiceField(choices=Membership.Role.choices)
