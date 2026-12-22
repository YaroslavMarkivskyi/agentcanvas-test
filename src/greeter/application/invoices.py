from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import Any

from greeter.application.ports import Clock, InvoiceRepository
from greeter.domain.invoices import NewInvoiceData, create_invoice, validate_new_invoice_data


@dataclass(frozen=True, slots=True)
class SaveManuallyEnteredInvoice:
    freelancer_id: str
    invoice_number: str
    amount_minor: object
    currency_code: str
    client_name: str
    client_email: str
    due_date: object


@dataclass(frozen=True, slots=True)
class SaveManuallyEnteredInvoiceResult:
    invoice: object | None
    errors: list[dict[str, str]]
    request_fingerprint: str


def _normalize_amount_minor(amount_minor: object) -> str:
    if isinstance(amount_minor, int):
        return str(amount_minor)
    if isinstance(amount_minor, str):
        stripped = amount_minor.strip()
        if not stripped:
            return stripped
        try:
            amount = Decimal(stripped)
            if amount == amount.to_integral_value():
                return str(int(amount))
        except (InvalidOperation, OverflowError, ValueError):
            pass
        return stripped
    return str(amount_minor).strip()


def _normalize_due_date(due_date: object) -> str:
    if isinstance(due_date, date):
        return due_date.isoformat()
    return str(due_date).strip()


def _canonicalize_request(command: SaveManuallyEnteredInvoice) -> dict[str, Any]:
    return {
        "freelancer_id": command.freelancer_id.strip(),
        "invoice_number": command.invoice_number.strip(),
        "amount_minor": _normalize_amount_minor(command.amount_minor),
        "currency_code": command.currency_code.strip().upper(),
        "client_name": command.client_name.strip(),
        "client_email": command.client_email.strip().lower(),
        "due_date": _normalize_due_date(command.due_date),
    }


def request_fingerprint(command: SaveManuallyEnteredInvoice) -> str:
    payload = json.dumps(_canonicalize_request(command), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def save_manually_entered_invoice(
    command: SaveManuallyEnteredInvoice,
    repository: InvoiceRepository,
    clock: Clock,
) -> SaveManuallyEnteredInvoiceResult:
    normalized = _canonicalize_request(command)
    data = NewInvoiceData(**normalized)
    errors = validate_new_invoice_data(data)
    fingerprint = request_fingerprint(command)
    if errors:
        return SaveManuallyEnteredInvoiceResult(invoice=None, errors=[asdict(error) for error in errors], request_fingerprint=fingerprint)
    invoice = create_invoice(data, clock.now())
    saved = repository.save(invoice)
    return SaveManuallyEnteredInvoiceResult(invoice=saved, errors=[], request_fingerprint=fingerprint)
