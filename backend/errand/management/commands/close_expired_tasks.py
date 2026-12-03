from django.core.management.base import BaseCommand

from errand.services.expiry_service import close_expired_tasks


class Command(BaseCommand):
    help = 'Close overdue open orders and refund their escrow in batches of 100.'

    def handle(self, *args, **options):
        self.stdout.write(f'已过期并退款 {close_expired_tasks()} 单。')
