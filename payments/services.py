"""Корзина и оформление заказа: связывает fraud-проверку, банк и таблицы БД.

Порядок оплаты (checkout):
1. корзина не пуста;
2. fraud-проверка (до любых денег);
3. в одной транзакции БД: проверить баланс, пометить товары проданными (marketplace.services),
       сформировать банковский номер операции, сохранить запись Payment и очистить корзину;
4. любая ошибка на шаге 3 откатывает ВСЁ (товары снова Active, деньги на месте),
       а попытка сохраняется в Payment со статусом ошибки.
"""
from decimal import Decimal

from django.db import transaction

from marketplace.models import ItemListing
from marketplace.services import PurchaseError, purchase_listing

from . import bank, fraud
from .models import CartItem, Payment, PaymentItem


class CartError(Exception):
    """Нельзя изменить корзину (текст показывается пользователю)."""


class CheckoutError(Exception):
    """Оплата не прошла (текст показывается пользователю)."""


class ItemUnavailable(Exception):
    """Внутренняя: конкретный товар из корзины уже нельзя купить."""


def add_to_cart(user, listing):
    if listing.status != 'Active':
        raise CartError('This item is no longer available.')
    if listing.seller_id == user.pk:
        raise CartError('You cannot add your own listing to the cart.')
    _, created = CartItem.objects.get_or_create(user=user, listing=listing)
    if not created:
        raise CartError('This item is already in your cart.')


def remove_from_cart(user, listing_id):
    deleted, _ = CartItem.objects.filter(user=user, listing_id=listing_id).delete()
    return bool(deleted)


def get_cart(user):
    return list(
        CartItem.objects.filter(user=user)
        .select_related('listing', 'listing__category', 'listing__seller')
    )


def cart_total(items):
    """Сумма только по товарам, которые ещё можно купить."""
    return sum((i.listing.price for i in items if i.listing.status == 'Active'), Decimal('0'))


def _record(user, listings, total, status, reason='', reference=''):
    payment = Payment.objects.create(
        user=user, total=total, status=status, reason=reason, bank_reference=reference,
    )
    PaymentItem.objects.bulk_create([
        PaymentItem(payment=payment, listing=item, title=item.title, price=item.price)
        for item in listings
    ])
    return payment


def checkout(user):
    """Оплачивает корзину пользователя. Возвращает Payment или бросает CheckoutError."""
    items = get_cart(user)
    if not items:
        raise CheckoutError('Your cart is empty.')
    listings = [i.listing for i in items]
    total = sum((l.price for l in listings), Decimal('0'))

    # 1. Fraud-проверка — до того, как что-либо списывается.
    verdict = fraud.evaluate(user, total, len(listings))
    if not verdict.approved:
        _record(user, listings, total, Payment.FRAUD_REJECTED, verdict.message)
        raise CheckoutError(f'Payment rejected by the fraud check. {verdict.message}')

    # 2. Проверка единого баланса + перевод в purchase_listing + запись платежа — одной транзакцией.
    try:
        with transaction.atomic():
            user.refresh_from_db(fields=['balance'])
            if user.balance < total:
                raise bank.InsufficientFunds(balance=user.balance, required=total)

            for listing in listings:
                try:
                    purchase_listing(listing.pk, buyer=user)
                except PurchaseError as exc:
                    raise ItemUnavailable(f'"{listing.title}": {exc}') from exc

            fresh = list(ItemListing.objects.filter(pk__in=[l.pk for l in listings]).select_related('seller'))
            fresh_total = sum((l.price for l in fresh), Decimal('0'))
            reference = bank.pay(user, fresh)
            payment = _record(user, fresh, fresh_total, Payment.SUCCESS, '', reference)
            CartItem.objects.filter(user=user).delete()
    except ItemUnavailable as exc:
        _record(user, listings, total, Payment.UNAVAILABLE, str(exc))
        raise CheckoutError(f'{exc} Remove it from the cart and try again.') from exc
    except bank.InsufficientFunds as exc:
        _record(user, listings, total, Payment.INSUFFICIENT_FUNDS, str(exc))
        raise CheckoutError(str(exc)) from exc

    return payment