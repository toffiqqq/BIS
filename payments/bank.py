"""Банк (имитация): хранит балансы, проверяет достаточность средств, переводит деньги."""
import uuid
from decimal import Decimal

from django.conf import settings

from .models import BankAccount


class BankError(Exception):
    """Любая ошибка банка."""


class InsufficientFunds(BankError):
    def __init__(self, balance, required):
        self.balance = balance
        self.required = required
        self.shortfall = required - balance
        super().__init__(
            f'Not enough funds: you need {required} KZT, but your balance is {balance} KZT '
            f'(short by {self.shortfall} KZT).'
        )


def initial_balance():
    return Decimal(str(getattr(settings, 'PAYMENTS_INITIAL_BALANCE', '50000')))


def get_account(user):
    """Счёт пользователя; при первом обращении создаётся со стартовым балансом."""
    account, _ = BankAccount.objects.get_or_create(user=user, defaults={'balance': initial_balance()})
    return account


def pay(buyer, listings):
    """Переводит деньги покупателя продавцам. Вызывать ВНУТРИ transaction.atomic().

    Счета блокируются (SELECT ... FOR UPDATE) в порядке id, чтобы одновременные
    платежи не списали деньги дважды и не зашли в взаимную блокировку.
    Если денег не хватает — бросает InsufficientFunds, и ничего не списывается.
    Возвращает номер операции в банке.
    """
    total = sum((item.price for item in listings), Decimal('0'))
    seller_ids = {item.seller_id for item in listings}

    # Гарантируем, что все нужные счета существуют, затем блокируем их в стабильном порядке.
    get_account(buyer)
    for seller_id in seller_ids:
        BankAccount.objects.get_or_create(user_id=seller_id, defaults={'balance': initial_balance()})
    ids = sorted(seller_ids | {buyer.pk})
    accounts = {a.user_id: a for a in BankAccount.objects.select_for_update().filter(user_id__in=ids).order_by('user_id')}

    buyer_account = accounts[buyer.pk]
    if buyer_account.balance < total:
        raise InsufficientFunds(balance=buyer_account.balance, required=total)

    buyer_account.balance -= total
    buyer_account.save(update_fields=['balance', 'updated_at'])
    for item in listings:
        seller_account = accounts[item.seller_id]
        seller_account.balance += item.price
        seller_account.save(update_fields=['balance', 'updated_at'])

    return f'BNK-{uuid.uuid4().hex[:12].upper()}'
