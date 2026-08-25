from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from books.models import Book
from borrowings.models import Borrowing
from payments.models import Payment


@override_settings(STRIPE_SECRET_KEY="sk_test_fake")
class PaymentTests(APITestCase):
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

    @patch("payments.services.stripe.checkout.Session.create")
    def test_borrowing_creates_checkout_payment(self, create_session):
        create_session.return_value = SimpleNamespace(
            id="cs_test_regular", url="https://checkout.stripe.test/regular"
        )

        response = self.client.post(
            reverse("borrowings:borrowing-list"),
            {
                "book": self.book.pk,
                "expected_return_date": (
                    timezone.localdate() + timedelta(days=3)
                ),
            },
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        payment = Payment.objects.get(type=Payment.Type.PAYMENT)
        self.assertEqual(payment.money_to_pay, Decimal("4.50"))
        self.assertEqual(payment.session_id, "cs_test_regular")
        self.assertEqual(
            response.data["payments"][0]["session_url"],
            payment.session_url,
        )

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_success_marks_verified_payment_as_paid(self, retrieve_session):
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
            session_url="https://checkout.stripe.test/paid",
        )
        retrieve_session.return_value = SimpleNamespace(payment_status="paid")

        self.client.force_authenticate(user=None)
        response = self.client.get(
            reverse("payments:success"), {"session_id": payment.session_id}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PAID)

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_success_rejects_unpaid_session(self, retrieve_session):
        borrowing = Borrowing.objects.create(
            user=self.user,
            book=self.book,
            expected_return_date=timezone.localdate() + timedelta(days=1),
        )
        payment = Payment.objects.create(
            borrowing=borrowing,
            type=Payment.Type.PAYMENT,
            money_to_pay=Decimal("1.50"),
            session_id="cs_test_unpaid",
        )
        retrieve_session.return_value = SimpleNamespace(
            payment_status="unpaid"
        )

        response = self.client.get(
            reverse("payments:success"), {"session_id": payment.session_id}
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)

    def test_success_requires_session_id(self):
        response = self.client.get(reverse("payments:success"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_returns_message(self):
        response = self.client.get(reverse("payments:cancel"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @patch("payments.services.stripe.checkout.Session.create")
    def test_overdue_return_creates_fine(self, create_session):
        create_session.return_value = SimpleNamespace(
            id="cs_test_fine", url="https://checkout.stripe.test/fine"
        )
        borrowing = Borrowing.objects.create(
            user=self.user,
            book=self.book,
            borrow_date=timezone.localdate() - timedelta(days=5),
            expected_return_date=timezone.localdate() - timedelta(days=2),
        )

        response = self.client.post(
            reverse("borrowings:borrowing-return-book", args=[borrowing.pk])
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        fine = Payment.objects.get(borrowing=borrowing, type=Payment.Type.FINE)
        self.assertEqual(fine.money_to_pay, Decimal("6.00"))
        self.assertEqual(fine.session_id, "cs_test_fine")
        self.assertEqual(
            response.data["payments"][0]["session_url"],
            fine.session_url,
        )
