"""Банк (имитация): работает с единым балансом пользователя (User.balance)."""
import uuid
from django.utils.translation import gettext as _


class BankError(Exception):
    """Любая ошибка банка."""


class InsufficientFunds(BankError):
    def __init__(self, balance, required):
        self.balance = balance
        self.required = required
        self.shortfall = required - balance
        super().__init__(
            _(
                'Not enough funds: you need %(required)s KZT, but your balance is %(balance)s KZT '
                '(short by %(shortfall)s KZT).'
            ) % {
                'required': required,
                'balance': balance,
                'shortfall': self.shortfall,
            }
        )


def pay(buyer, listings):
    """Возвращает номер банковской операции. Сам перевод денег выполняется в purchase_listing()."""
    return f'BNK-{uuid.uuid4().hex[:12].upper()}'