from __future__ import annotations

from collections.abc import Sequence
from enum import Enum, StrEnum


def enum_values(enum_cls: type[Enum]) -> Sequence[str]:
    """Return the stored string values for a Python enum."""
    return [str(member.value) for member in enum_cls]


class AccountType(StrEnum):
    """Supported account and category types."""

    ASSET = "asset"
    LIABILITY = "liability"
    INCOME = "income"
    EXPENSE = "expense"
    EQUITY = "equity"


class BookRole(StrEnum):
    """Membership roles for a book."""

    OWNER = "owner"
    EDITOR = "editor"
    VIEWER = "viewer"


class TransactionKind(StrEnum):
    """Supported transaction kinds."""

    STANDARD = "standard"
    TRANSFER = "transfer"
    SPLIT = "split"
    INVESTMENT = "investment"
    REVERSAL = "reversal"
    REFUND = "refund"


class CurrencyKind(StrEnum):
    """Supported currency kinds."""

    FIAT = "fiat"
    CRYPTO = "crypto"
