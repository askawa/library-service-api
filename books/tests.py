from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from books.models import Book


class BookApiTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="reader@example.com", password="test-pass-123"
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

    def test_authenticated_user_can_list_and_retrieve_books(self):
        self.client.force_authenticate(self.user)

        list_response = self.client.get(reverse("books:book-list"))
        detail_response = self.client.get(
            reverse("books:book-detail", args=[self.book.pk])
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_response.data["results"]), 1)
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)

    def test_anonymous_user_cannot_list_books(self):
        response = self.client.get(reverse("books:book-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_staff_can_create_update_and_delete_book(self):
        self.client.force_authenticate(self.staff)
        payload = {
            "title": "Clean Code",
            "author": "Robert Martin",
            "cover": Book.Cover.HARD,
            "inventory": 3,
            "daily_fee": "2.00",
        }

        create_response = self.client.post(reverse("books:book-list"), payload)
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)

        detail_url = reverse(
            "books:book-detail",
            args=[create_response.data["id"]],
        )
        update_response = self.client.patch(detail_url, {"inventory": 5})
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(update_response.data["inventory"], 5)

        delete_response = self.client.delete(detail_url)
        self.assertEqual(
            delete_response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

    def test_regular_user_cannot_modify_books(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            reverse("books:book-detail", args=[self.book.pk]),
            {"inventory": 10},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_inventory_and_daily_fee_are_validated(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            reverse("books:book-list"),
            {
                "title": "Invalid",
                "author": "Author",
                "cover": Book.Cover.HARD,
                "inventory": -1,
                "daily_fee": "0.00",
            },
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("inventory", response.data)
        self.assertIn("daily_fee", response.data)
