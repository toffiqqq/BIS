"""Запуск тестов с автоматическим отчётом (Markdown).

    python manage.py test payments --testrunner payments.reporting.ReportRunner
    # или короче:
    python manage.py payments_test_report

Отчёт: reports/payments_test_report.md (итоги + результат каждого теста + текст ошибок).
"""
import platform
import time
import unittest
from datetime import datetime
from pathlib import Path

import django
from django.conf import settings
from django.db import connection
from django.test.runner import DiscoverRunner

REPORT_PATH = Path(settings.BASE_DIR) / 'reports' / 'payments_test_report.md'
ICONS = {'PASS': '✅ PASS', 'FAIL': '❌ FAIL', 'ERROR': '💥 ERROR', 'SKIP': '⏭ SKIP'}


class RecordingResult(unittest.TextTestResult):
    """Обычный текстовый результат + запоминает исход каждого теста."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []
        self._started = {}

    def startTest(self, test):
        self._started[test.id()] = time.perf_counter()
        super().startTest(test)

    def _record(self, test, outcome, detail=''):
        elapsed = time.perf_counter() - self._started.pop(test.id(), time.perf_counter())
        doc = (getattr(test, '_testMethodDoc', '') or '').strip().splitlines()
        self.records.append({
            'group': test.__class__.__name__,
            'name': getattr(test, '_testMethodName', str(test)),
            'doc': doc[0].strip() if doc else '',
            'outcome': outcome,
            'detail': detail,
            'seconds': elapsed,
        })

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, 'PASS')

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, 'FAIL', self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, 'ERROR', self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, 'SKIP', reason)


def build_report(records, started, finished):
    count = lambda outcome: sum(1 for r in records if r['outcome'] == outcome)  # noqa: E731
    total, passed = len(records), count('PASS')
    failed, errors, skipped = count('FAIL'), count('ERROR'), count('SKIP')
    verdict = 'ВСЕ ТЕСТЫ ПРОЙДЕНЫ ✅' if total and passed + skipped == total else 'ЕСТЬ ОШИБКИ ❌'
    esc = lambda text: text.replace('|', '\\|')  # noqa: E731

    lines = [
        '# Отчёт о тестировании: корзина, оплата, банк и fraud',
        '',
        f'**Итог: {verdict}**',
        '',
        '## Окружение',
        '',
        f'- Дата запуска: {started:%Y-%m-%d %H:%M:%S}',
        f'- Python {platform.python_version()}, Django {django.get_version()}',
        f'- База данных: {connection.vendor}',
        f'- Длительность: {(finished - started).total_seconds():.2f} с',
        '',
        '## Сводка',
        '',
        '| Всего | Пройдено | Провалено | Ошибки | Пропущено |',
        '|---:|---:|---:|---:|---:|',
        f'| {total} | {passed} | {failed} | {errors} | {skipped} |',
        '',
        '## Результаты по тестам',
        '',
        '| № | Группа | Что проверяется | Результат | Время, с |',
        '|---:|---|---|---|---:|',
    ]
    for number, rec in enumerate(records, 1):
        lines.append(
            f"| {number} | {rec['group']} | {esc(rec['doc'] or rec['name'])} | "
            f"{ICONS[rec['outcome']]} | {rec['seconds']:.3f} |"
        )

    problems = [r for r in records if r['outcome'] in ('FAIL', 'ERROR')]
    if problems:
        lines += ['', '## Подробности ошибок', '']
        for rec in problems:
            lines += [f"### {rec['group']}.{rec['name']}", '', '```', rec['detail'].rstrip(), '```', '']
    return '\n'.join(lines) + '\n'


class ReportRunner(DiscoverRunner):
    """Обычный раннер Django, который после прогона пишет Markdown-отчёт."""

    def get_resultclass(self):
        return super().get_resultclass() or RecordingResult

    def run_suite(self, suite, **kwargs):
        started = datetime.now()
        result = super().run_suite(suite, **kwargs)
        records = getattr(result, 'records', None)
        if records is not None:
            REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
            REPORT_PATH.write_text(build_report(records, started, datetime.now()), encoding='utf-8')
            print(f'\nTest report written to {REPORT_PATH}')
        return result
