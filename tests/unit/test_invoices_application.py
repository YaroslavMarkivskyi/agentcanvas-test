from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

import pytest

from greeter.application.invoices import (
    SaveManuallyEnteredInvoice,
    request_fingerprint,
    save_manually_entered_invoice,
)


@dataclass
class DummyRepository:
    saved: list[object]

    def save(self, invoice: object) -> object:
        self.saved.append(invoice)
        return invoice


@dataclass
class DummyClock:
    moment: datetime

    def now(self) -> datetime:
        return self.moment


def test_valid_manual_invoice_is_saved_unpaid_with_clock_created_at() -> None:
    repository = DummyRepository(saved=[])
    clock = DummyClock(moment=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc))
    command = SaveManuallyEnteredInvoice(
        freelancer_id="freelancer-1",
        invoice_number="INV-1042",
        amount_minor=125000,
        currency_code="usd",
        client_name="Acme Design",
        client_email="accounts@acmedesign.example",
        due_date="2026-12-15",
    )

    result = save_manually_entered_invoice(command, repository, clock)

    assert result.errors == []
    assert result.invoice is not None
    assert result.invoice.paid_at is None
    assert result.invoice.created_at == clock.moment
    assert repository.saved == [result.invoice]


def test_missing_invoice_fields_are_reported_together() -> None:
    repository = DummyRepository(saved=[])
    clock = DummyClock(moment=datetime.now(tz=timezone.utc))
    command = SaveManuallyEnteredInvoice(
        freelancer_id="freelancer-1",
        invoice_number=" ",
        amount_minor="",
        currency_code="usd",
        client_name="",
        client_email="",
        due_date="",
    )

    result = save_manually_entered_invoice(command, repository, clock)

    assert result.invoice is None
    assert result.errors == [
        {"field": "invoice_number", "message": "invoice_number is required"},
        {"field": "amount_minor", "message": "amount_minor must be greater than zero"},
        {"field": "client_name", "message": "client_name is required"},
        {"field": "client_email", "message": "client_email is required"},
        {"field": "due_date", "message": "due_date is required"},
    ]
    assert repository.saved == []


@pytest.mark.parametrize("amount_minor", [0, -25, "not-a-number", "1250.50"])
def test_non_positive_or_non_integer_amount_is_rejected(amount_minor: object) -> None:
    repository = DummyRepository(saved=[])
    clock = DummyClock(moment=datetime.now(tz=timezone.utc))
    command = SaveManuallyEnteredInvoice(
        freelancer_id="freelancer-1",
        invoice_number="INV-1",
        amount_minor=amount_minor,
        currency_code="usd",
        client_name="Acme Design",
        client_email="accounts@acmedesign.example",
        due_date="2026-12-15",
    )

    result = save_manually_entered_invoice(command, repository, clock)

    assert result.invoice is None
    assert any(error["field"] == "amount_minor" and error["message"] == "amount_minor must be greater than zero" for error in result.errors)
    assert repository.saved == []


def test_unassigned_three_letter_currency_code_is_rejected() -> None:
    repository = DummyRepository(saved=[])
    clock = DummyClock(moment=datetime.now(tz=timezone.utc))
    command = SaveManuallyEnteredInvoice(
        freelancer_id="freelancer-1",
        invoice_number="INV-1",
        amount_minor=125000,
        currency_code="zzz",
        client_name="Acme Design",
        client_email="accounts@acmedesign.example",
        due_date="2026-12-15",
    )

    result = save_manually_entered_invoice(command, repository, clock)

    assert result.invoice is None
    assert {"field": "currency_code", "message": "currency_code must be a valid ISO 4217 code"} in result.errors
    assert repository.saved == []


def test_invalid_client_email_is_rejected() -> None:
    repository = DummyRepository(saved=[])
    clock = DummyClock(moment=datetime.now(tz=timezone.utc))
    command = SaveManuallyEnteredInvoice(
        freelancer_id="freelancer-1",
        invoice_number="INV-1",
        amount_minor=125000,
        currency_code="usd",
        client_name="Acme Design",
        client_email="accounts-at-acmedesign.example",
        due_date="2026-12-15",
    )

    result = save_manually_entered_invoice(command, repository, clock)

    assert result.invoice is None
    assert any(error["field"] == "client_email" and error["message"] == "client_email must be a valid email address" for error in result.errors)
    assert repository.saved == []


def test_equivalent_retry_payloads_have_the_same_fingerprint() -> None:
    first = SaveManuallyEnteredInvoice("freelancer-1", "INV-1", 1250, "usd", "Acme Design", "accounts@acmedesign.example", "2026-12-15")
    second = SaveManuallyEnteredInvoice(" freelancer-1 ", "INV-1", "1250.00", "USD", " Acme Design ", "ACCOUNTS@ACMEDESIGN.EXAMPLE", date(2026, 12, 15))

    assert request_fingerprint(first) == request_fingerprint(second)
