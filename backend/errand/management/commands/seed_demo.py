from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from scripts.generate_seed_data import seed_demo


class Command(BaseCommand):
    help = 'Populate a migrated SQLite database with reproducible campus errand demo data.'

    def add_arguments(self, parser):
        parser.add_argument('--as-of', type=date.fromisoformat, help='UTC reference date (YYYY-MM-DD).')
        parser.add_argument('--reset', action='store_true', help='Replace all existing business data in this database.')

    def handle(self, *args, **options):
        if 'errand_user' not in connection.introspection.table_names():
            raise CommandError('Run migrate against the demo database first.')
        reference = options['as_of'] or timezone.now().date()
        counts = seed_demo(reference, reset=options['reset'])
        summary = ', '.join(f'{name}={count}' for name, count in counts.items())
        self.stdout.write(self.style.SUCCESS(f'{connection.settings_dict["NAME"]} ({reference} UTC): {summary}'))
