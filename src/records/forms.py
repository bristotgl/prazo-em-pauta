from django import forms

from organizations.models import Membership

from .deadlines import OVERVIEW_DEADLINE_CHOICES, UPCOMING_DAYS, DeadlineState
from .models import Record

DEFAULT_PAGE_SIZE = 25
SAVED_FILTER_FIELDS = ("search", "recipient", "responsible", "deadline", "status", "order")


def responsibility_choices(organization_id):
    return (
        Membership.objects.filter(organization_id=organization_id)
        .select_related("user")
        .order_by("user__display_name", "user__email", "pk")
    )


def responsibility_choice_label(membership):
    name = membership.user.display_name
    return f"{name} ({membership.user.email})" if name else membership.user.email


class ResponsibleMemberField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return responsibility_choice_label(obj)


class RecordFilterForm(forms.Form):
    search = forms.CharField(
        label="Buscar",
        max_length=100,
        required=False,
        widget=forms.SearchInput(
            attrs={"class": "form-control", "placeholder": "Nº do documento ou do procedimento"}
        ),
    )
    recipient = forms.CharField(
        label="Destinatário",
        required=False,
        max_length=200,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    responsible = forms.CharField(
        label="Responsável",
        required=False,
        max_length=19,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    deadline = forms.ChoiceField(
        label="Prazo",
        required=False,
        choices=[
            ("", "Todos os prazos"),
            *OVERVIEW_DEADLINE_CHOICES,
            (DeadlineState.FUTURE, f"Mais de {UPCOMING_DAYS} dias"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    status = forms.ChoiceField(
        label="Situação",
        choices=[
            ("active", "Em acompanhamento"),
            ("all", "Todas as situações"),
            ("closed", "Encerrados"),
            *Record.Status.choices,
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    order = forms.ChoiceField(
        label="Ordenar por",
        choices=[
            ("priority", "Prioridade"),
            ("due_on", "Data-limite mais antiga"),
            ("newest_sent", "Envio mais recente"),
            ("oldest_sent", "Envio mais antigo"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    page_size = forms.TypedChoiceField(
        label="Registros por página",
        choices=[(DEFAULT_PAGE_SIZE, "25"), (50, "50")],
        coerce=int,
        widget=forms.Select(attrs={"class": "form-select", "form": "record-filters"}),
    )

    def __init__(self, query, *, recipients=(), responsible_memberships=()):
        data = query.copy()
        for field, default in (
            ("status", "active"),
            ("order", "priority"),
            ("page_size", DEFAULT_PAGE_SIZE),
        ):
            if not data.get(field):
                data[field] = str(default)
        super().__init__(data)

        choices = [(recipient, recipient) for recipient in recipients]
        selected = data.get("recipient", "")
        if selected and len(selected) <= 200 and (selected, selected) not in choices:
            choices.append((selected, selected))
        self.fields["recipient"].widget.choices = [("", "Todos os destinatários"), *choices]

        responsible_choices = [
            ("", "Todos os responsáveis"),
            ("mine", "Meus registros"),
            ("unassigned", "Sem responsável"),
        ]
        responsible_choices.extend(
            (str(member.pk), responsibility_choice_label(member))
            for member in responsible_memberships
        )
        selected = data.get("responsible", "")
        if (
            selected.isascii()
            and selected.isdecimal()
            and len(selected) <= 19
            and not any(key == selected for key, _ in responsible_choices)
        ):
            responsible_choices.append((selected, "Responsável indisponível"))
        self.fields["responsible"].widget.choices = responsible_choices

    def clean_responsible(self):
        value = self.cleaned_data["responsible"]
        if value in ("", "mine", "unassigned") or (
            value.isascii() and value.isdecimal() and int(value) > 0
        ):
            return value
        raise forms.ValidationError("Selecione um filtro de responsável válido.")

    def saved_filters(self):
        return {
            field: self.cleaned_data[field]
            for field in SAVED_FILTER_FIELDS
            if self.cleaned_data.get(field)
        }


class RecordDeleteForm(forms.Form):
    version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)


class SavedViewNameForm(forms.Form):
    name = forms.CharField(max_length=100)


class RecordForm(forms.ModelForm):
    responsible = ResponsibleMemberField(
        queryset=Membership.objects.none(),
        label="Responsável",
        required=False,
        empty_label="Sem responsável",
        error_messages={"invalid_choice": "Selecione um membro ativo desta organização."},
    )

    class Meta:
        model = Record
        fields = [
            "document_type",
            "document_number",
            "recipient",
            "responsible",
            "sent_on",
            "due_on",
            "procedure_type",
            "procedure_number",
            "response_received_on",
            "notes",
        ]
        widgets = {
            **{
                field: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
                for field in ("sent_on", "due_on", "response_received_on")
            },
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, organization_id, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["responsible"].queryset = responsibility_choices(organization_id)
        for field in self.fields.values():
            if not field.widget.is_hidden:
                field.widget.attrs["class"] = (
                    "form-select" if isinstance(field.widget, forms.Select) else "form-control"
                )

    def clean(self):
        cleaned_data = super().clean()
        if "procedure_type" in cleaned_data and "procedure_number" in cleaned_data:
            if cleaned_data["procedure_number"] and not cleaned_data["procedure_type"]:
                self.add_error("procedure_type", "Selecione o tipo de procedimento.")
            elif cleaned_data["procedure_type"] and not cleaned_data["procedure_number"]:
                self.add_error("procedure_number", "Informe o número do procedimento.")
        return cleaned_data


class RecordEditForm(RecordForm):
    version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    deadline_reason = forms.CharField(
        label="Justificativa da alteração do prazo",
        help_text="Usada quando a data-limite é definida, alterada ou removida.",
        max_length=300,
        required=False,
    )

    class Meta(RecordForm.Meta):
        fields = [*RecordForm.Meta.fields, "status"]
