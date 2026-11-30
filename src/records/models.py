from uuid import uuid4

from django.conf import settings
from django.db import models


class Record(models.Model):
    class DocumentType(models.TextChoices):
        OFFICIAL_LETTER = "official_letter", "Ofício"
        APPEAL = "appeal", "Recurso"

    class ProcedureType(models.TextChoices):
        FACT_NOTICE = "fact_notice", "Notícia de Fato"
        PAC = "pac", "PAC"

    class Status(models.TextChoices):
        AWAITING_RESPONSE = "awaiting_response", "Aguardando resposta"
        RESPONDED = "responded", "Respondido"
        COMPLETED = "completed", "Concluído"
        CLOSED_WITHOUT_RESPONSE = "closed_without_response", "Encerrado sem resposta"
        CANCELED = "canceled", "Cancelado"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="records"
    )
    document_type = models.CharField("tipo de documento", max_length=20, choices=DocumentType)
    document_number = models.CharField("número do documento", max_length=100)
    procedure_type = models.CharField(
        "tipo de procedimento", max_length=20, choices=ProcedureType, blank=True
    )
    procedure_number = models.CharField("número do procedimento", max_length=100, blank=True)
    recipient = models.CharField("destinatário", max_length=200)
    responsible = models.ForeignKey(
        "organizations.Membership",
        on_delete=models.SET_NULL,
        related_name="assigned_records",
        null=True,
        blank=True,
        verbose_name="responsável",
    )
    sent_on = models.DateField("data de envio")
    due_on = models.DateField("data-limite", null=True, blank=True)
    response_received_on = models.DateField("data da resposta", null=True, blank=True)
    notes = models.CharField("observação", max_length=1000, blank=True)
    status = models.CharField(
        "situação", max_length=24, choices=Status, default=Status.AWAITING_RESPONSE
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_records"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="updated_records"
    )
    updated_at = models.DateTimeField(auto_now=True)
    version = models.PositiveIntegerField(default=1, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(procedure_type="", procedure_number="")
                    | (~models.Q(procedure_type="") & ~models.Q(procedure_number=""))
                ),
                name="record_has_complete_procedure",
            ),
        ]

    def __str__(self):
        return f"{self.get_document_type_display()} {self.document_number}"


class DeadlineChange(models.Model):
    record = models.ForeignKey(Record, on_delete=models.CASCADE, related_name="deadline_changes")
    previous_due_on = models.DateField(null=True, blank=True)
    new_due_on = models.DateField(null=True, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="deadline_changes"
    )
    changed_at = models.DateTimeField(auto_now_add=True)
    reason = models.CharField(max_length=300, blank=True)


class SavedView(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="saved_views"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_views"
    )
    name = models.CharField(max_length=100)
    filters = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "owner", "name"], name="unique_owner_saved_view_name"
            ),
        ]

    def __str__(self):
        return self.name
