from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from typing import Final
from uuid import UUID, uuid4


# ISO 4217 alphabetic codes assigned by the ISO 4217 maintenance agency.
# Kept locally to avoid making invoice validation depend on a third-party package.
ISO_4217_CURRENCY_CODES: Final[frozenset[str]] = frozenset(
    """
    AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND
    BOB BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF CLP CNY COP
    COU CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL
    GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD
    JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD
    MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MXV MYR MZN NAD NGN
    NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF
    SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS
    TMT TND TOP TRY TTD TWD TZS UAH UGX USD USN UYI UYU UYW UZS VED VES
    VND VUV WST XAF XAG XAU XBA XBB XBC XBD XCD XDR XOF XPD XPF XPT XSU
    XTS XUA XXX YER ZAR ZMW ZWG
    """.split()
)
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
    elif data.currency_code.strip().upper() not in ISO_4217_CURRENCY_CODES:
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
