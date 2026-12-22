from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from typing import Final
from uuid import UUID, uuid4


ISO_4217_CURRENCY_CODE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[A-Z]{3}$")
EMAIL_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvoiceDomainError(Exception):
    """Base class for invoice business rule failures."""


@dataclass(frozen=True, slots=True)
class InvoiceValidationError:
    field: str
    message: str


class InvoiceValidationException(InvoiceDomainError):
    def __init__(self, errors: list[InvoiceValidationError]) -> None:
        super().__init__("Invalid invoice data")
        self.errors = errors


@dataclass(frozen=True, slots=True)
class Invoice:
    id: UUID
    freelancer_id: str
    invoice_number: str
    amount_minor: int
    currency_code: str
    client_name: str
    client_email: str
    due_date: date
    paid_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class NewInvoiceData:
    freelancer_id: str
    invoice_number: str
    amount_minor: object
    currency_code: str
    client_name: str
    client_email: str
    due_date: object


def validate_new_invoice_data(data: NewInvoiceData) -> list[InvoiceValidationError]:
    errors: list[InvoiceValidationError] = []
    if not data.invoice_number.strip():
        errors.append(InvoiceValidationError("invoice_number", "invoice_number is required"))
    try:
        amount_minor = int(data.amount_minor)
        if amount_minor <= 0:
            raise ValueError
    except (TypeError, ValueError):
        errors.append(InvoiceValidationError("amount_minor", "amount_minor must be greater than zero"))
    if not data.currency_code.strip():
        errors.append(InvoiceValidationError("currency_code", "currency_code is required"))
    elif not ISO_4217_CURRENCY_CODE_PATTERN.fullmatch(data.currency_code.strip()):
        errors.append(InvoiceValidationError("currency_code", "currency_code must be a valid ISO 4217 code"))
    if not data.client_name.strip():
        errors.append(InvoiceValidationError("client_name", "client_name is required"))
    if not data.client_email.strip():
        errors.append(InvoiceValidationError("client_email", "client_email is required"))
    elif not EMAIL_PATTERN.fullmatch(data.client_email.strip()):
        errors.append(InvoiceValidationError("client_email", "client_email must be a valid email address"))
    if not str(data.due_date).strip():
        errors.append(InvoiceValidationError("due_date", "due_date is required"))
    else:
        try:
            date.fromisoformat(str(data.due_date))
        except ValueError:
            errors.append(InvoiceValidationError("due_date", "due_date must be a valid ISO date"))
    return errors


def create_invoice(data: NewInvoiceData, created_at: datetime) -> Invoice:
    errors = validate_new_invoice_data(data)
    if errors:
        raise InvoiceValidationException(errors)
    return Invoice(
        id=uuid4(),
        freelancer_id=data.freelancer_id,
        invoice_number=data.invoice_number.strip(),
        amount_minor=int(data.amount_minor),
        currency_code=data.currency_code.strip().upper(),
        client_name=data.client_name.strip(),
        client_email=data.client_email.strip(),
        due_date=date.fromisoformat(str(data.due_date)),
        paid_at=None,
        created_at=created_at.astimezone(timezone.utc),
    )
