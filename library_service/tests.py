from django.test import TestCase
from django.urls import reverse


class DocumentationTests(TestCase):
    def test_schema_and_documentation_pages_are_available(self):
        for name in ("schema", "swagger-ui", "redoc"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)

