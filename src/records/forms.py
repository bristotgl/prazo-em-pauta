from django import forms

from .models import Record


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
