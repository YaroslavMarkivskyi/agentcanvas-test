from __future__ import annotations

from typing import Protocol
from datetime import datetime

from greeter.domain.invoices import Invoice


class Clock(Protocol):
    def now(self) -> datetime:
        ...


class InvoiceRepository(Protocol):
    def save(self, invoice: Invoice) -> Invoice:
        ...
