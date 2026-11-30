import csv
from unicodedata import normalize

from .deadlines import deadline_label

CSV_COLUMNS = (
    "Documento",
    "Procedimento",
    "Destinatário",
    "Responsável",
    "Data de envio",
    "Data-limite",
    "Prazo",
    "Situação",
)


class CsvBuffer:
    def write(self, value):
        return value


def spreadsheet_text(value):
    normalized = normalize("NFKC", value)
    if normalized.lstrip().startswith(("=", "+", "-", "@")):
        return "\t" + value
    if normalized.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def record_csv_rows(records, *, today):
    writer = csv.writer(CsvBuffer(), delimiter=";", quoting=csv.QUOTE_ALL)
    yield "\ufeff" + writer.writerow(CSV_COLUMNS)
    for record in records.iterator(chunk_size=1000):
        procedure = ""
        if record.procedure_number:
            procedure = f"{record.get_procedure_type_display()} {record.procedure_number}"
        row = (
            str(record),
            procedure,
            record.recipient,
            str(record.responsible) if record.responsible_id else "",
            record.sent_on.strftime("%d/%m/%Y"),
            record.due_on.strftime("%d/%m/%Y") if record.due_on else "",
            deadline_label(record, today),
            record.get_status_display(),
        )
        yield writer.writerow(spreadsheet_text(value) for value in row)
