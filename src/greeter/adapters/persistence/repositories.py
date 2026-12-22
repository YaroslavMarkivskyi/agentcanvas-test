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
    _INVOICE_NUMBER_CONSTRAINT = "uq_invoices_freelancer_invoice_number"
    _IDEMPOTENCY_KEY_CONSTRAINT = "uq_idempotency_records_freelancer_operation_key"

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
            if self._is_constraint(exc, self._INVOICE_NUMBER_CONSTRAINT):
                raise InvoiceNumberConflictError from exc
            raise

    def _idempotency_record(self, *, freelancer_id: str, operation: str, idempotency_key: str) -> IdempotencyRecordModel | None:
        return self._session.execute(
            select(IdempotencyRecordModel).where(
                IdempotencyRecordModel.freelancer_id == freelancer_id,
                IdempotencyRecordModel.operation == operation,
                IdempotencyRecordModel.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()

    def _replay_idempotency_record(self, record: IdempotencyRecordModel, fingerprint: str) -> Invoice:
        if record.request_fingerprint != fingerprint:
            raise IdempotencyKeyReusedError()
        invoice = self._session.get(InvoiceModel, record.invoice_id)
        assert invoice is not None
        return self._to_domain(invoice)

    @staticmethod
    def _constraint_name(exc: IntegrityError) -> str | None:
        return getattr(getattr(exc.orig, "diag", None), "constraint_name", None)

    @classmethod
    def _is_constraint(cls, exc: IntegrityError, constraint_name: str) -> bool:
        if cls._constraint_name(exc) == constraint_name:
            return True
        constraint_columns = {
            cls._INVOICE_NUMBER_CONSTRAINT: "invoices.freelancer_id, invoices.invoice_number",
            cls._IDEMPOTENCY_KEY_CONSTRAINT: (
                "idempotency_records.freelancer_id, "
                "idempotency_records.operation, idempotency_records.idempotency_key"
            ),
        }
        return constraint_columns.get(constraint_name) in str(exc.orig)

    def create_invoice_idempotently(self, *, invoice: Invoice, idempotency_key: str, operation: str = "create_invoice", request_fingerprint_value: str | None = None) -> Invoice:
        fingerprint = request_fingerprint_value or f"{invoice.freelancer_id}:{invoice.invoice_number}:{invoice.amount_minor}:{invoice.currency_code}:{invoice.client_name}:{invoice.client_email}:{invoice.due_date}"
        try:
            with self._session.begin():
                existing = self._idempotency_record(
                    freelancer_id=invoice.freelancer_id,
                    operation=operation,
                    idempotency_key=idempotency_key,
                )
                if existing is not None:
                    return self._replay_idempotency_record(existing, fingerprint)
                self._session.add(self._to_model(invoice))
                self._session.add(IdempotencyRecordModel(id=uuid4(), freelancer_id=invoice.freelancer_id, operation=operation, idempotency_key=idempotency_key, request_fingerprint=fingerprint, invoice_id=invoice.id, created_at=datetime.now(timezone.utc)))
                self._session.flush()
                return invoice
        except IntegrityError as exc:
            if self._is_constraint(exc, self._IDEMPOTENCY_KEY_CONSTRAINT):
                self._session.rollback()
                existing = self._idempotency_record(
                    freelancer_id=invoice.freelancer_id,
                    operation=operation,
                    idempotency_key=idempotency_key,
                )
                assert existing is not None
                return self._replay_idempotency_record(existing, fingerprint)
            if self._is_constraint(exc, self._INVOICE_NUMBER_CONSTRAINT):
                self._session.rollback()
                raise InvoiceNumberConflictError from exc
            raise
