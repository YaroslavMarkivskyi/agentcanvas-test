from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from greeter.domain.invoices import Invoice

from .models import IdempotencyRecordModel, InvoiceModel


class InvoiceNumberConflictError(Exception):
    pass


class IdempotencyKeyReusedError(Exception):
    pass


class SqlAlchemyInvoiceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _to_model(self, invoice: Invoice) -> InvoiceModel:
        return InvoiceModel(
            id=invoice.id,
            freelancer_id=invoice.freelancer_id,
            invoice_number=invoice.invoice_number,
            amount_minor=invoice.amount_minor,
            currency_code=invoice.currency_code,
            client_name=invoice.client_name,
            client_email=invoice.client_email,
            due_date=invoice.due_date,
            paid_at=invoice.paid_at,
            created_at=invoice.created_at,
        )

    def _to_domain(self, model: InvoiceModel) -> Invoice:
        return Invoice(
            id=model.id,
            freelancer_id=model.freelancer_id,
            invoice_number=model.invoice_number,
            amount_minor=model.amount_minor,
            currency_code=model.currency_code,
            client_name=model.client_name,
            client_email=model.client_email,
            due_date=model.due_date,
            paid_at=model.paid_at,
            created_at=model.created_at,
        )

    def save(self, invoice: Invoice) -> Invoice:
        self._session.add(self._to_model(invoice))
        self._flush_or_translate()
        return invoice

    def _flush_or_translate(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise InvoiceNumberConflictError from exc

    def create_invoice_idempotently(self, *, invoice: Invoice, idempotency_key: str, operation: str = "create_invoice", request_fingerprint_value: str | None = None) -> Invoice:
        fingerprint = request_fingerprint_value or f"{invoice.freelancer_id}:{invoice.invoice_number}:{invoice.amount_minor}:{invoice.currency_code}:{invoice.client_name}:{invoice.client_email}:{invoice.due_date}"
        try:
            with self._session.begin():
                existing = self._session.execute(select(IdempotencyRecordModel).where(IdempotencyRecordModel.freelancer_id == invoice.freelancer_id, IdempotencyRecordModel.operation == operation, IdempotencyRecordModel.idempotency_key == idempotency_key)).scalar_one_or_none()
                if existing is not None:
                    if existing.request_fingerprint != fingerprint:
                        raise IdempotencyKeyReusedError()
                    found = self._session.get(InvoiceModel, existing.invoice_id)
                    assert found is not None
                    return self._to_domain(found)
                self._session.add(self._to_model(invoice))
                self._session.add(IdempotencyRecordModel(id=uuid4(), freelancer_id=invoice.freelancer_id, operation=operation, idempotency_key=idempotency_key, request_fingerprint=fingerprint, invoice_id=invoice.id, created_at=datetime.now(timezone.utc)))
                self._session.flush()
                return invoice
        except IntegrityError as exc:
            self._session.rollback()
            raise InvoiceNumberConflictError from exc
