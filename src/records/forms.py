from django import forms

from .deadlines import OVERVIEW_DEADLINE_CHOICES, UPCOMING_DAYS, DeadlineState
from .models import Record

DEFAULT_PAGE_SIZE = 25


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
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, query, *, recipients):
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


class RecordForm(forms.ModelForm):
    class Meta:
        model = Record
        fields = [
            "document_type",
            "document_number",
            "recipient",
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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
