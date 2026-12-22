from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
import os
import subprocess
import sys
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from greeter.adapters.persistence.models import InvoiceModel
from greeter.adapters.persistence.repositories import SqlAlchemyInvoiceRepository
from greeter.domain.invoices import Invoice


ROOT = Path(__file__).parents[2]


def test_upgrade_head_creates_schema_that_persists_invoices(tmp_path: Path) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'greeter.db'}"
    environment = {**os.environ, "DATABASE_URL": database_url}

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=environment,
        check=True,
    )

    with Session(create_engine(database_url, future=True)) as session:
        invoice = Invoice(
            id=uuid4(),
            freelancer_id="freelancer-1",
            invoice_number="INV-1042",
            amount_minor=125000,
            currency_code="USD",
            client_name="Acme Design",
            client_email="accounts@acmedesign.example",
            due_date=date(2026, 12, 15),
            paid_at=None,
            created_at=datetime.now(timezone.utc),
        )
        SqlAlchemyInvoiceRepository(session).save(invoice)
        session.commit()

        saved = session.scalar(select(InvoiceModel).where(InvoiceModel.id == invoice.id))
        assert saved is not None
        assert saved.invoice_number == invoice.invoice_number
        assert saved.amount_minor == invoice.amount_minor
        assert saved.currency_code == invoice.currency_code
        assert saved.client_name == invoice.client_name
        assert saved.client_email == invoice.client_email
        assert saved.due_date == invoice.due_date
        assert saved.created_at == invoice.created_at.replace(tzinfo=None)
        assert saved.paid_at is None
