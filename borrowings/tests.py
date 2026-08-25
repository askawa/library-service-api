from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from books.models import Book
from borrowings.models import Borrowing


class BorrowingApiTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="reader@example.com", password="test-pass-123"
        )
        self.other_user = get_user_model().objects.create_user(
            email="other@example.com", password="test-pass-123"
        )
        self.staff = get_user_model().objects.create_user(
            email="staff@example.com", password="test-pass-123", is_staff=True
        )
        self.book = Book.objects.create(
            title="Django for APIs",
            author="William Vincent",
            cover=Book.Cover.SOFT,
            inventory=2,
            daily_fee=Decimal("1.50"),
        )
        self.client.force_authenticate(self.user)

    def create_borrowing(self, user=None, book=None, returned=False):
        borrowing_user = user
        if borrowing_user is None:
            borrowing_user = self.user

        borrowed_book = book
        if borrowed_book is None:
            borrowed_book = self.book

        actual_return_date = None
        if returned:
            actual_return_date = timezone.localdate()

        borrowing = Borrowing.objects.create(
            user=borrowing_user,
            book=borrowed_book,
            expected_return_date=timezone.localdate() + timedelta(days=3),
            actual_return_date=actual_return_date,
        )
        return borrowing

    def test_create_borrowing_decreases_inventory(self):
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
        self.book.refresh_from_db()
        self.assertEqual(self.book.inventory, 1)
        self.assertEqual(response.data["user"], self.user.pk)

    def test_cannot_borrow_out_of_stock_book(self):
        self.book.inventory = 0
        self.book.save(update_fields=("inventory",))

        response = self.client.post(
            reverse("borrowings:borrowing-list"),
            {
                "book": self.book.pk,
                "expected_return_date": (
                    timezone.localdate() + timedelta(days=1)
                ),
            },
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Borrowing.objects.count(), 0)

    def test_expected_return_date_cannot_be_in_past(self):
        response = self.client.post(
            reverse("borrowings:borrowing-list"),
            {
                "book": self.book.pk,
                "expected_return_date": (
                    timezone.localdate() - timedelta(days=1)
                ),
            },
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_regular_user_sees_only_own_borrowings(self):
        own = self.create_borrowing()
        self.create_borrowing(user=self.other_user)

        response = self.client.get(reverse("borrowings:borrowing-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        borrowing_ids = []
        for item in response.data["results"]:
            borrowing_ids.append(item["id"])

        self.assertEqual(borrowing_ids, [own.pk])

    def test_staff_can_filter_by_user_and_active_state(self):
        active = self.create_borrowing(user=self.other_user)
        self.create_borrowing(user=self.other_user, returned=True)
        self.create_borrowing(user=self.user)
        self.client.force_authenticate(self.staff)

        response = self.client.get(
            reverse("borrowings:borrowing-list"),
            {"user_id": self.other_user.pk, "is_active": "true"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        borrowing_ids = []
        for item in response.data["results"]:
            borrowing_ids.append(item["id"])

        self.assertEqual(borrowing_ids, [active.pk])

    def test_invalid_is_active_filter_returns_400(self):
        response = self.client.get(
            reverse("borrowings:borrowing-list"), {"is_active": "maybe"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_user_cannot_retrieve_another_users_borrowing(self):
        borrowing = self.create_borrowing(user=self.other_user)
        response = self.client.get(
            reverse("borrowings:borrowing-detail", args=[borrowing.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_return_borrowing_restores_inventory_once(self):
        borrowing = self.create_borrowing()
        initial_inventory = self.book.inventory
        url = reverse("borrowings:borrowing-return-book", args=[borrowing.pk])

        first_response = self.client.post(url)
        second_response = self.client.post(url)

        self.assertEqual(first_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            second_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        borrowing.refresh_from_db()
        self.book.refresh_from_db()
        self.assertEqual(borrowing.actual_return_date, timezone.localdate())
        self.assertEqual(self.book.inventory, initial_inventory + 1)
