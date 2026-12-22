from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from greeter.adapters.persistence.models import Base, IdempotencyRecordModel, InvoiceModel
from greeter.adapters.persistence.repositories import IdempotencyKeyReusedError, InvoiceNumberConflictError, SqlAlchemyInvoiceRepository
from greeter.domain.invoices import Invoice


@pytest.fixture()
def session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as session:
        yield session


def make_invoice(*, freelancer_id: str = "freelancer-1", invoice_number: str = "INV-1042") -> Invoice:
    return Invoice(id=uuid4(), freelancer_id=freelancer_id, invoice_number=invoice_number, amount_minor=125000, currency_code="USD", client_name="Acme Design", client_email="accounts@acmedesign.example", due_date=date(2026, 12, 15), paid_at=None, created_at=datetime.now(timezone.utc))


def test_create_invoice_idempotently_replays_original_invoice(session: Session) -> None:
    repo = SqlAlchemyInvoiceRepository(session)
    invoice = make_invoice()
    saved = repo.create_invoice_idempotently(invoice=invoice, idempotency_key="key-1")
    session.commit()
    replayed = repo.create_invoice_idempotently(invoice=invoice, idempotency_key="key-1")
    assert replayed.id == saved.id
    assert session.scalar(select(func.count()).select_from(InvoiceModel)) == 1
    assert session.scalar(select(func.count()).select_from(IdempotencyRecordModel)) == 1


def test_idempotency_key_constraint_race_replays_winning_invoice(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = SqlAlchemyInvoiceRepository(session)
    winning_invoice = make_invoice()
    repo.create_invoice_idempotently(invoice=winning_invoice, idempotency_key="key-1")
    session.commit()

    original_flush = session.flush
    calls = 0

    def flush_with_idempotency_conflict() -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            class Diagnostics:
                constraint_name = "uq_idempotency_records_freelancer_operation_key"

            class DuplicateKeyError(Exception):
                diag = Diagnostics()

            raise IntegrityError("INSERT", {}, DuplicateKeyError())
        original_flush()

    monkeypatch.setattr(session, "flush", flush_with_idempotency_conflict)

    replayed = repo.create_invoice_idempotently(
        invoice=make_invoice(), idempotency_key="key-1"
    )

    assert replayed.id == winning_invoice.id
    assert session.scalar(select(func.count()).select_from(InvoiceModel)) == 1


def test_idempotency_key_constraint_race_rejects_different_payload(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = SqlAlchemyInvoiceRepository(session)
    repo.create_invoice_idempotently(invoice=make_invoice(), idempotency_key="key-1")
    session.commit()

    def raise_idempotency_conflict() -> None:
        class Diagnostics:
            constraint_name = "uq_idempotency_records_freelancer_operation_key"

        class DuplicateKeyError(Exception):
            diag = Diagnostics()

        raise IntegrityError("INSERT", {}, DuplicateKeyError())

    monkeypatch.setattr(session, "flush", raise_idempotency_conflict)

    with pytest.raises(IdempotencyKeyReusedError):
        repo.create_invoice_idempotently(
            invoice=make_invoice(invoice_number="INV-9999"), idempotency_key="key-1"
        )


def test_create_invoice_idempotently_rejects_reused_key_with_different_payload(session: Session) -> None:
    repo = SqlAlchemyInvoiceRepository(session)
    invoice = make_invoice()
    repo.create_invoice_idempotently(invoice=invoice, idempotency_key="key-1")
    session.commit()
    other = make_invoice(invoice_number="INV-9999")
    with pytest.raises(IdempotencyKeyReusedError):
        repo.create_invoice_idempotently(invoice=other, idempotency_key="key-1")
    assert session.scalar(select(func.count()).select_from(InvoiceModel)) == 1


def test_invoice_number_unique_per_freelancer(session: Session) -> None:
    repo = SqlAlchemyInvoiceRepository(session)
    repo.save(make_invoice())
    session.commit()
    with pytest.raises(InvoiceNumberConflictError):
        repo.save(make_invoice())
        session.commit()
    assert session.scalar(select(func.count()).select_from(InvoiceModel)) == 1


def test_same_invoice_number_allowed_for_different_freelancers(session: Session) -> None:
    repo = SqlAlchemyInvoiceRepository(session)
    repo.save(make_invoice(freelancer_id="freelancer-1"))
    repo.save(make_invoice(freelancer_id="freelancer-2"))
    session.commit()
    assert session.scalar(select(func.count()).select_from(InvoiceModel)) == 2
