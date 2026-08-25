from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django_q.models import Schedule
from rest_framework import status
from rest_framework.test import APITestCase

from books.models import Book
from borrowings.models import Borrowing
from notifications.services import send_telegram_message
from notifications.tasks import notify_overdue_borrowings
from payments.models import Payment


class TelegramServiceTests(TestCase):
    @override_settings(TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")
    @patch("notifications.services.requests.post")
    def test_missing_configuration_skips_request(self, post):
        self.assertFalse(send_telegram_message("Hello"))
        post.assert_not_called()

    @override_settings(TELEGRAM_BOT_TOKEN="token", TELEGRAM_CHAT_ID="123")
    @patch("notifications.services.requests.post")
    def test_message_is_sent_to_configured_chat(self, post):
        post.return_value = Mock()

        result = send_telegram_message("Hello")

        self.assertTrue(result)
        post.assert_called_once_with(
            "https://api.telegram.org/bottoken/sendMessage",
            json={"chat_id": "123", "text": "Hello"},
            timeout=10,
        )
        post.return_value.raise_for_status.assert_called_once()


class NotificationTaskTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="reader@example.com", password="test-pass-123"
        )
        self.book = Book.objects.create(
            title="Django for APIs",
            author="William Vincent",
            cover=Book.Cover.SOFT,
            inventory=3,
            daily_fee=Decimal("1.50"),
        )

    @patch("notifications.tasks.send_telegram_message")
    def test_only_active_overdue_borrowings_are_reported(self, send_message):
        Borrowing.objects.create(
            user=self.user,
            book=self.book,
            expected_return_date=timezone.localdate() - timedelta(days=1),
        )
        Borrowing.objects.create(
            user=self.user,
            book=self.book,
            expected_return_date=timezone.localdate() - timedelta(days=2),
            actual_return_date=timezone.localdate(),
        )
        Borrowing.objects.create(
            user=self.user,
            book=self.book,
            expected_return_date=timezone.localdate() + timedelta(days=1),
        )

        count = notify_overdue_borrowings()

        self.assertEqual(count, 1)
        send_message.assert_called_once()

    def test_setup_periodic_task_is_idempotent(self):
        call_command("setup_periodic_tasks")
        call_command("setup_periodic_tasks")
        schedules = Schedule.objects.filter(name="daily-overdue-borrowings")
        self.assertEqual(schedules.count(), 1)
        self.assertEqual(schedules.get().schedule_type, Schedule.DAILY)


class NotificationIntegrationTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="reader@example.com", password="test-pass-123"
        )
        self.book = Book.objects.create(
            title="Django for APIs",
            author="William Vincent",
            cover=Book.Cover.SOFT,
            inventory=2,
            daily_fee=Decimal("1.50"),
        )
        self.client.force_authenticate(self.user)

    @patch("borrowings.views.enqueue_new_borrowing")
    def test_new_borrowing_is_queued(self, enqueue):
        response = self.client.post(
            reverse("borrowings:borrowing-list"),
            {
                "book": self.book.pk,
                "expected_return_date": (
                    timezone.localdate() + timedelta(days=2)
                ),
            },
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        enqueue.assert_called_once_with(response.data["id"])

    @override_settings(STRIPE_SECRET_KEY="sk_test_fake")
    @patch("payments.views.enqueue_payment_success")
    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_successful_payment_is_queued(self, retrieve, enqueue):
        borrowing = Borrowing.objects.create(
            user=self.user,
            book=self.book,
            expected_return_date=timezone.localdate() + timedelta(days=1),
        )
        payment = Payment.objects.create(
            borrowing=borrowing,
            type=Payment.Type.PAYMENT,
            money_to_pay=Decimal("1.50"),
            session_id="cs_test_paid",
        )
        retrieve.return_value = SimpleNamespace(payment_status="paid")

        response = self.client.get(
            reverse("payments:success"), {"session_id": payment.session_id}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        enqueue.assert_called_once_with(payment.pk)
