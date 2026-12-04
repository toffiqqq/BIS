"""Fraud-сервис: решает, можно ли пропустить платёж к банку."""
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from .models import Payment
from .rules import FraudLimits, check_rules


@dataclass
class FraudVerdict:
    approved: bool
    reasons: list = field(default_factory=list)

    @property
    def message(self):
        return ' '.join(self.reasons)


def get_limits():
    """Лимиты берутся из settings (PAYMENTS_FRAUD_*), иначе — значения по умолчанию."""
    defaults = FraudLimits()
    return FraudLimits(
        max_total=Decimal(str(getattr(settings, 'PAYMENTS_FRAUD_MAX_TOTAL', defaults.max_total))),
        max_items=getattr(settings, 'PAYMENTS_FRAUD_MAX_ITEMS', defaults.max_items),
        max_failed_attempts=getattr(settings, 'PAYMENTS_FRAUD_MAX_FAILED', defaults.max_failed_attempts),
        window_minutes=getattr(settings, 'PAYMENTS_FRAUD_WINDOW_MINUTES', defaults.window_minutes),
    )


def evaluate(user, total, item_count):
    """Проверяет платёж по правилам и истории неудачных попыток пользователя."""
    limits = get_limits()
    since = timezone.now() - timedelta(minutes=limits.window_minutes)
    recent_failures = (
        Payment.objects.filter(user=user, created_at__gte=since)
        .exclude(status=Payment.SUCCESS)
        .count()
    )
    reasons = check_rules(total, item_count, recent_failures, limits)
    return FraudVerdict(approved=not reasons, reasons=reasons)
