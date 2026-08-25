from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase


class UserApiTests(APITestCase):
    def test_register_user(self):
        payload = {
            "email": "reader@example.com",
            "password": "test-pass-123",
            "first_name": "Ada",
            "last_name": "Lovelace",
        }

        response = self.client.post(reverse("users:create"), payload)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = get_user_model().objects.get(email=payload["email"])
        self.assertTrue(user.check_password(payload["password"]))
        self.assertNotIn("password", response.data)
        self.assertFalse(user.is_staff)

    def test_obtain_and_refresh_tokens(self):
        get_user_model().objects.create_user(
            email="reader@example.com", password="test-pass-123"
        )

        response = self.client.post(
            reverse("users:token-obtain"),
            {"email": "reader@example.com", "password": "test-pass-123"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        refresh_response = self.client.post(
            reverse("users:token-refresh"),
            {"refresh": response.data["refresh"]},
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_200_OK)

    def test_user_can_read_and_update_own_profile(self):
        user = get_user_model().objects.create_user(
            email="reader@example.com", password="test-pass-123"
        )
        self.client.force_authenticate(user)

        response = self.client.patch(
            reverse("users:me"), {"first_name": "Grace", "is_staff": True}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Grace")
        self.assertFalse(user.is_staff)

    def test_profile_requires_authentication(self):
        response = self.client.get(reverse("users:me"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
