from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from django_q.models import Schedule


class Command(BaseCommand):
    help = "Create the daily overdue-borrowings notification schedule."

    def handle(self, *args, **options):
        next_run = timezone.localtime().replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        if next_run <= timezone.localtime():
            next_run += timedelta(days=1)

        schedule, created = Schedule.objects.update_or_create(
            name="daily-overdue-borrowings",
            defaults={
                "func": "notifications.tasks.notify_overdue_borrowings",
                "schedule_type": Schedule.DAILY,
                "repeats": -1,
                "next_run": next_run,
            },
        )

        if created:
            action = "Created"
        else:
            action = "Updated"

        message = f"{action} daily overdue schedule."
        self.stdout.write(self.style.SUCCESS(message))
