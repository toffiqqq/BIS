"""Тесты корзины, оплаты, банка и fraud-проверки.

Первая строка docstring каждого теста попадает в отчёт (reports/payments_test_report.md),
поэтому она написана как описание проверки.

Запуск:                 python manage.py test payments
Запуск с отчётом:       python manage.py payments_test_report
"""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.messages import get_messages
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from marketplace.models import Category, ItemListing, Transaction, User

from . import bank
from .models import BankAccount, CartItem, Payment
from .rules import FraudLimits, check_rules


# --------------------------------------------------------------------------- helpers

def make_user(name):
    return User.objects.create_user(username=name, password='StrongPassword123!')


def make_listing(seller, category, price, title='Item', status='Active'):
    return ItemListing.objects.create(
        title=title, price=Decimal(price), status=status, seller=seller, category=category,
    )


def set_balance(user, amount):
    account = bank.get_account(user)
    account.balance = Decimal(amount)
    account.save()
    return account


def balance_of(user):
    return BankAccount.objects.get(user=user).balance


def flash(response):
    """Тексты сообщений (django.contrib.messages), показанных пользователю."""
    return [str(m) for m in get_messages(response.wsgi_request)]


class BaseShopTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Textbooks')
        self.seller = make_user('seller')
        self.seller2 = make_user('seller2')
        self.buyer = make_user('buyer')
        self.client.force_login(self.buyer)

    def put_in_cart(self, *listings):
        for listing in listings:
            CartItem.objects.create(user=self.buyer, listing=listing)


# --------------------------------------------------------------------------- fraud rules

class FraudRulesTests(SimpleTestCase):
    limits = FraudLimits(max_total=Decimal('100000'), max_items=5, max_failed_attempts=3, window_minutes=10)

    def test_clean_payment_has_no_reasons(self):
        """Обычный платёж (малая сумма, мало товаров, нет неудач) проходит fraud-проверку."""
        self.assertEqual(check_rules(Decimal('5000'), 2, 0, self.limits), [])

    def test_amount_above_limit_is_flagged(self):
        """Сумма выше лимита (100 000 KZT) отклоняется."""
        self.assertEqual(len(check_rules(Decimal('100000.01'), 1, 0, self.limits)), 1)

    def test_amount_equal_to_limit_is_allowed(self):
        """Граница: сумма ровно 100 000 KZT ещё допустима."""
        self.assertEqual(check_rules(Decimal('100000'), 1, 0, self.limits), [])

    def test_too_many_items_flagged(self):
        """Больше 5 товаров в одном платеже отклоняется, ровно 5 — допустимо."""
        self.assertEqual(check_rules(Decimal('10'), 5, 0, self.limits), [])
        self.assertEqual(len(check_rules(Decimal('10'), 6, 0, self.limits)), 1)

    def test_recent_failures_flagged(self):
        """3 неудачные попытки за окно времени блокируют платёж, 2 — ещё нет."""
        self.assertEqual(check_rules(Decimal('10'), 1, 2, self.limits), [])
        self.assertEqual(len(check_rules(Decimal('10'), 1, 3, self.limits)), 1)

    def test_several_violations_give_several_reasons(self):
        """Несколько нарушений сразу дают несколько причин в ответе."""
        self.assertEqual(len(check_rules(Decimal('999999'), 99, 99, self.limits)), 3)


# --------------------------------------------------------------------------- bank

class BankTests(BaseShopTest):
    def test_account_created_with_initial_balance(self):
        """Счёт создаётся при первом обращении со стартовым балансом 50 000 KZT."""
        self.assertFalse(BankAccount.objects.filter(user=self.buyer).exists())
        self.assertEqual(bank.get_account(self.buyer).balance, Decimal('50000'))

    @override_settings(PAYMENTS_INITIAL_BALANCE='1234')
    def test_initial_balance_is_configurable(self):
        """Стартовый баланс настраивается через settings.PAYMENTS_INITIAL_BALANCE."""
        self.assertEqual(bank.get_account(self.buyer).balance, Decimal('1234'))

    def test_pay_moves_money_from_buyer_to_seller(self):
        """Банк списывает сумму у покупателя и зачисляет её продавцу."""
        set_balance(self.buyer, 10000)
        set_balance(self.seller, 0)
        listing = make_listing(self.seller, self.category, 4000)
        with transaction.atomic():
            reference = bank.pay(self.buyer, [listing])
        self.assertEqual(balance_of(self.buyer), Decimal('6000'))
        self.assertEqual(balance_of(self.seller), Decimal('4000'))
        self.assertTrue(reference.startswith('BNK-'))

    def test_pay_with_insufficient_funds_changes_nothing(self):
        """При нехватке денег банк бросает InsufficientFunds и ничего не списывает."""
        set_balance(self.buyer, 1000)
        set_balance(self.seller, 0)
        listing = make_listing(self.seller, self.category, 4000)
        with self.assertRaises(bank.InsufficientFunds) as ctx:
            with transaction.atomic():
                bank.pay(self.buyer, [listing])
        self.assertEqual(ctx.exception.shortfall, Decimal('3000'))
        self.assertEqual(balance_of(self.buyer), Decimal('1000'))
        self.assertEqual(balance_of(self.seller), Decimal('0'))

    def test_pay_exact_balance_is_allowed(self):
        """Если сумма равна балансу, платёж проходит и баланс становится 0."""
        set_balance(self.buyer, 4000)
        listing = make_listing(self.seller, self.category, 4000)
        with transaction.atomic():
            bank.pay(self.buyer, [listing])
        self.assertEqual(balance_of(self.buyer), Decimal('0'))

    def test_database_rejects_negative_balance(self):
        """CHECK-ограничение в БД не даёт балансу уйти в минус."""
        account = bank.get_account(self.buyer)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BankAccount.objects.filter(pk=account.pk).update(balance=Decimal('-1'))


# --------------------------------------------------------------------------- cart

class CartTests(BaseShopTest):
    def test_cart_requires_login(self):
        """Анонимного пользователя корзина перенаправляет на вход."""
        self.client.logout()
        response = self.client.get(reverse('cart'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response['Location'])

    def test_add_to_cart(self):
        """Чужой активный товар добавляется в корзину."""
        listing = make_listing(self.seller, self.category, 1000)
        response = self.client.post(reverse('cart_add', args=[listing.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CartItem.objects.filter(user=self.buyer, listing=listing).exists())

    def test_add_requires_post(self):
        """Добавление в корзину через GET запрещено (405)."""
        listing = make_listing(self.seller, self.category, 1000)
        self.assertEqual(self.client.get(reverse('cart_add', args=[listing.pk])).status_code, 405)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_add_same_item_twice_keeps_one_row(self):
        """Повторное добавление того же товара не создаёт дубль и показывает сообщение."""
        listing = make_listing(self.seller, self.category, 1000)
        self.client.post(reverse('cart_add', args=[listing.pk]))
        response = self.client.post(reverse('cart_add', args=[listing.pk]))
        self.assertEqual(CartItem.objects.filter(user=self.buyer).count(), 1)
        self.assertIn('already in your cart', ' '.join(flash(response)))

    def test_cannot_add_own_listing(self):
        """Свой товар в корзину добавить нельзя."""
        own = make_listing(self.buyer, self.category, 1000)
        response = self.client.post(reverse('cart_add', args=[own.pk]))
        self.assertEqual(CartItem.objects.count(), 0)
        self.assertIn('own listing', ' '.join(flash(response)))

    def test_cannot_add_sold_listing(self):
        """Проданный товар в корзину добавить нельзя."""
        sold = make_listing(self.seller, self.category, 1000, status='Sold')
        response = self.client.post(reverse('cart_add', args=[sold.pk]))
        self.assertEqual(CartItem.objects.count(), 0)
        self.assertIn('no longer available', ' '.join(flash(response)))

    def test_external_next_url_is_ignored(self):
        """Параметр next на чужой сайт игнорируется (защита от open redirect)."""
        listing = make_listing(self.seller, self.category, 1000)
        response = self.client.post(
            reverse('cart_add', args=[listing.pk]), {'next': 'https://evil.example/phish'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('item_list'))

    def test_remove_from_cart(self):
        """Товар удаляется из корзины."""
        listing = make_listing(self.seller, self.category, 1000)
        self.put_in_cart(listing)
        self.client.post(reverse('cart_remove', args=[listing.pk]))
        self.assertEqual(CartItem.objects.count(), 0)

    def test_cart_page_shows_total_and_balance(self):
        """Страница корзины показывает итоговую сумму и баланс."""
        set_balance(self.buyer, 777)
        self.put_in_cart(make_listing(self.seller, self.category, 1000, 'A'),
                         make_listing(self.seller, self.category, 2500, 'B'))
        response = self.client.get(reverse('cart'))
        self.assertContains(response, '3500')
        self.assertContains(response, '777')
        self.assertContains(response, 'will be declined')  # баланс меньше суммы


# --------------------------------------------------------------------------- checkout

class CheckoutTests(BaseShopTest):
    def checkout(self):
        return self.client.post(reverse('checkout'))

    def test_checkout_requires_post(self):
        """Оплата через GET запрещена (405)."""
        self.assertEqual(self.client.get(reverse('checkout')).status_code, 405)

    def test_checkout_requires_login(self):
        """Анонимный пользователь не может оплатить."""
        self.client.logout()
        self.assertEqual(self.checkout().status_code, 302)
        self.assertEqual(Payment.objects.count(), 0)

    def test_empty_cart_shows_message_and_saves_nothing(self):
        """Оплата пустой корзины даёт сообщение и не создаёт записей Payment."""
        response = self.checkout()
        self.assertIn('empty', ' '.join(flash(response)))
        self.assertEqual(Payment.objects.count(), 0)

    def test_successful_payment(self):
        """Успешная оплата: товар продан, создана Transaction, платёж сохранён, корзина пуста."""
        set_balance(self.buyer, 10000)
        set_balance(self.seller, 0)
        listing = make_listing(self.seller, self.category, 4000, 'Calculus')
        self.put_in_cart(listing)

        response = self.checkout()

        listing.refresh_from_db()
        self.assertEqual(listing.status, 'Sold')
        self.assertEqual(Transaction.objects.get(listing=listing).buyer, self.buyer)
        payment = Payment.objects.get()
        self.assertEqual(payment.status, Payment.SUCCESS)
        self.assertEqual(payment.total, Decimal('4000'))
        self.assertTrue(payment.bank_reference.startswith('BNK-'))
        self.assertEqual([(i.title, i.price) for i in payment.items.all()], [('Calculus', Decimal('4000'))])
        self.assertEqual(CartItem.objects.filter(user=self.buyer).count(), 0)
        self.assertEqual(balance_of(self.buyer), Decimal('6000'))
        self.assertEqual(balance_of(self.seller), Decimal('4000'))
        self.assertIn('Payment successful', ' '.join(flash(response)))

    def test_payment_with_two_sellers_pays_each_seller(self):
        """Корзина из товаров двух продавцов: каждый продавец получает свою сумму."""
        set_balance(self.buyer, 20000)
        set_balance(self.seller, 0)
        set_balance(self.seller2, 0)
        self.put_in_cart(make_listing(self.seller, self.category, 3000),
                         make_listing(self.seller2, self.category, 5000))
        self.checkout()
        self.assertEqual(balance_of(self.buyer), Decimal('12000'))
        self.assertEqual(balance_of(self.seller), Decimal('3000'))
        self.assertEqual(balance_of(self.seller2), Decimal('5000'))

    def test_insufficient_funds_writes_message_and_changes_nothing(self):
        """Не хватает денег: понятное сообщение, товар остаётся Active, деньги и корзина не тронуты."""
        set_balance(self.buyer, 1000)
        set_balance(self.seller, 0)
        listing = make_listing(self.seller, self.category, 4000)
        self.put_in_cart(listing)

        response = self.checkout()

        text = ' '.join(flash(response))
        self.assertIn('Not enough funds', text)
        self.assertIn('4000', text)
        self.assertIn('1000', text)
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'Active')
        self.assertFalse(Transaction.objects.exists())
        self.assertEqual(balance_of(self.buyer), Decimal('1000'))
        self.assertEqual(balance_of(self.seller), Decimal('0'))
        self.assertEqual(CartItem.objects.filter(user=self.buyer).count(), 1)

    def test_insufficient_funds_attempt_is_saved_in_database(self):
        """Неудачная попытка (нехватка денег) сохраняется в БД со статусом и причиной."""
        set_balance(self.buyer, 1000)
        self.put_in_cart(make_listing(self.seller, self.category, 4000, 'Laptop'))
        self.checkout()
        payment = Payment.objects.get()
        self.assertEqual(payment.status, Payment.INSUFFICIENT_FUNDS)
        self.assertIn('Not enough funds', payment.reason)
        self.assertEqual([i.title for i in payment.items.all()], ['Laptop'])

    @override_settings(PAYMENTS_FRAUD_MAX_TOTAL=1000)
    def test_fraud_rejects_too_large_amount(self):
        """Fraud отклоняет слишком крупный платёж ДО банка: деньги не списаны, попытка сохранена."""
        set_balance(self.buyer, 50000)
        listing = make_listing(self.seller, self.category, 5000)
        self.put_in_cart(listing)

        response = self.checkout()

        self.assertIn('fraud check', ' '.join(flash(response)))
        self.assertEqual(Payment.objects.get().status, Payment.FRAUD_REJECTED)
        self.assertEqual(balance_of(self.buyer), Decimal('50000'))
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'Active')

    @override_settings(PAYMENTS_FRAUD_MAX_ITEMS=1)
    def test_fraud_rejects_too_many_items(self):
        """Fraud отклоняет платёж с числом товаров выше лимита."""
        self.put_in_cart(make_listing(self.seller, self.category, 100, 'A'),
                         make_listing(self.seller, self.category, 100, 'B'))
        self.checkout()
        self.assertEqual(Payment.objects.get().status, Payment.FRAUD_REJECTED)

    def test_fraud_blocks_after_repeated_failures(self):
        """После 3 неудачных попыток подряд следующая (даже корректная) отклоняется fraud-проверкой."""
        for _ in range(3):
            Payment.objects.create(user=self.buyer, total=Decimal('10'), status=Payment.INSUFFICIENT_FUNDS)
        set_balance(self.buyer, 50000)
        listing = make_listing(self.seller, self.category, 1000)
        self.put_in_cart(listing)

        self.checkout()

        self.assertEqual(Payment.objects.order_by('-id').first().status, Payment.FRAUD_REJECTED)
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'Active')

    def test_old_failures_do_not_block(self):
        """Неудачи старше окна (10 минут) не учитываются и платёж проходит."""
        for _ in range(3):
            Payment.objects.create(user=self.buyer, total=Decimal('10'), status=Payment.INSUFFICIENT_FUNDS)
        Payment.objects.update(created_at=timezone.now() - timedelta(hours=1))
        set_balance(self.buyer, 50000)
        self.put_in_cart(make_listing(self.seller, self.category, 1000))
        self.checkout()
        self.assertEqual(Payment.objects.order_by('-id').first().status, Payment.SUCCESS)

    def test_successful_payments_do_not_count_as_failures(self):
        """Успешные платежи не считаются подозрительными, сколько бы их ни было."""
        for _ in range(5):
            Payment.objects.create(user=self.buyer, total=Decimal('10'), status=Payment.SUCCESS)
        set_balance(self.buyer, 50000)
        self.put_in_cart(make_listing(self.seller, self.category, 1000))
        self.checkout()
        self.assertEqual(Payment.objects.order_by('-id').first().status, Payment.SUCCESS)

    def test_unavailable_item_rolls_back_everything(self):
        """Если один товар уже продан, откатывается весь платёж: другие товары и деньги не тронуты."""
        set_balance(self.buyer, 50000)
        good = make_listing(self.seller, self.category, 1000, 'Good')
        gone = make_listing(self.seller, self.category, 2000, 'Gone')
        self.put_in_cart(good, gone)
        ItemListing.objects.filter(pk=gone.pk).update(status='Sold')  # купили, пока лежал в корзине

        response = self.checkout()

        self.assertIn('Gone', ' '.join(flash(response)))
        good.refresh_from_db()
        self.assertEqual(good.status, 'Active')
        self.assertFalse(Transaction.objects.exists())
        self.assertEqual(balance_of(self.buyer), Decimal('50000'))
        self.assertEqual(Payment.objects.get().status, Payment.UNAVAILABLE)

    def test_unexpected_error_rolls_back_everything(self):
        """Непредвиденная ошибка банка откатывает транзакцию: товар снова Active, Transaction нет."""
        listing = make_listing(self.seller, self.category, 1000)
        self.put_in_cart(listing)
        with mock.patch('payments.services.bank.pay', side_effect=RuntimeError('bank down')):
            with self.assertRaises(RuntimeError):
                self.checkout()
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'Active')
        self.assertFalse(Transaction.objects.exists())

    def test_cannot_pay_twice_for_same_cart(self):
        """Повторная оплата после успеха невозможна: корзина уже пуста, деньги списаны один раз."""
        set_balance(self.buyer, 10000)
        self.put_in_cart(make_listing(self.seller, self.category, 4000))
        self.checkout()
        response = self.checkout()
        self.assertIn('empty', ' '.join(flash(response)))
        self.assertEqual(balance_of(self.buyer), Decimal('6000'))
        self.assertEqual(Payment.objects.filter(status=Payment.SUCCESS).count(), 1)

    def test_payments_page_shows_history(self):
        """Страница «My payments» показывает историю: и успешные, и неудачные платежи."""
        set_balance(self.buyer, 1000)
        Payment.objects.create(user=self.buyer, total=Decimal('10'), status=Payment.SUCCESS, bank_reference='BNK-TEST')
        self.put_in_cart(make_listing(self.seller, self.category, 4000))
        self.checkout()  # неудачная
        response = self.client.get(reverse('payments'))
        self.assertContains(response, 'BNK-TEST')
        self.assertContains(response, 'Success')
        self.assertContains(response, 'Insufficient funds')

    def test_full_flow_via_http(self):
        """Сквозной сценарий: добавить в корзину, открыть корзину, оплатить, увидеть сообщение об успехе."""
        listing = make_listing(self.seller, self.category, 2500, 'Notebook')
        self.client.post(reverse('cart_add', args=[listing.pk]))
        self.assertContains(self.client.get(reverse('cart')), 'Notebook')
        response = self.client.post(reverse('checkout'), follow=True)
        self.assertContains(response, 'Payment successful')
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'Sold')
