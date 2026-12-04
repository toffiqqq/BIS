"""Правила fraud-проверки — чистые функции без Django и без БД.

Благодаря этому правила легко тестировать отдельно от остальной системы.
"""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class FraudLimits:
    max_total: Decimal = Decimal('100000')   # максимальная сумма одного платежа, KZT
    max_items: int = 5                       # максимум товаров в одном платеже
    max_failed_attempts: int = 3             # столько неудачных попыток подряд — блок
    window_minutes: int = 10                 # окно времени для подсчёта неудачных попыток


def check_rules(total, item_count, recent_failures, limits=FraudLimits()):
    """Возвращает список причин отклонения. Пустой список = платёж чист."""
    reasons = []
    if total > limits.max_total:
        reasons.append(
            f'Amount {total} KZT is above the allowed limit of {limits.max_total} KZT per payment.'
        )
    if item_count > limits.max_items:
        reasons.append(
            f'Too many items in one payment ({item_count}); the limit is {limits.max_items}.'
        )
    if recent_failures >= limits.max_failed_attempts:
        reasons.append(
            f'Too many failed payment attempts ({recent_failures}) in the last '
            f'{limits.window_minutes} minutes. Please try again later.'
        )
    return reasons
