from django.conf import settings
from django.db import models
from django.db.models import Q


class BankAccount(models.Model):
    """Счёт пользователя в «банке» (имитация). Баланс хранится в БД."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='bank_account',
    )
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Страховка на уровне БД: баланс никогда не уходит в минус.
            models.CheckConstraint(condition=Q(balance__gte=0), name='bank_account_balance_gte_0'),
        ]

    def __str__(self):
        return f'{self.user} — {self.balance} KZT'


class CartItem(models.Model):
    """Позиция в корзине. Один и тот же товар нельзя добавить дважды."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart_items',
    )
    listing = models.ForeignKey(
        'marketplace.ItemListing', on_delete=models.CASCADE, related_name='in_carts',
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-added_at',)
        constraints = [
            models.UniqueConstraint(fields=('user', 'listing'), name='cart_unique_user_listing'),
        ]

    def __str__(self):
        return f'{self.user}: {self.listing}'


class Payment(models.Model):
    """Попытка оплаты корзины — и успешная, и неуспешная (для истории и fraud-проверки)."""
    SUCCESS = 'success'
    INSUFFICIENT_FUNDS = 'insufficient_funds'
    FRAUD_REJECTED = 'fraud_rejected'
    UNAVAILABLE = 'unavailable'
    STATUS_CHOICES = [
        (SUCCESS, 'Success'),
        (INSUFFICIENT_FUNDS, 'Insufficient funds'),
        (FRAUD_REJECTED, 'Rejected by fraud check'),
        (UNAVAILABLE, 'Item unavailable'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='payments',
    )
    total = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    reason = models.TextField(blank=True)
    bank_reference = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at', '-id')

    def __str__(self):
        return f'Payment {self.pk}: {self.user} {self.total} KZT [{self.status}]'


class PaymentItem(models.Model):
    """Что входило в платёж. Название и цена сохраняются как «снимок» на момент оплаты."""
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='items')
    listing = models.ForeignKey(
        'marketplace.ItemListing', on_delete=models.PROTECT, related_name='payment_items',
    )
    title = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f'{self.title} ({self.price} KZT)'
