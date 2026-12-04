"""Запускает тесты приложения payments и пишет отчёт reports/payments_test_report.md.

    python manage.py payments_test_report
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Run the payments tests and write reports/payments_test_report.md'

    def handle(self, *args, **options):
        call_command('test', 'payments', testrunner='payments.reporting.ReportRunner', verbosity=2)
