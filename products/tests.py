from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Product


@override_settings(
    DATABASES={
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }
)
class PromptToProductsTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        Product.objects.create(name="Banana", description="", price="10.00")
        Product.objects.create(name="Popcorn", description="", price="25.00")
        Product.objects.create(name="Milk", description="", price="30.00")

    @patch("products.views.extract_items_with_quantities")
    def test_prompt_to_products_returns_matches_with_quantities(self, mock_extract):
        mock_extract.return_value = [
            {"name": "banana", "quantity": 5, "unit": "kg"},
            {"name": "popcorn", "quantity": 2, "unit": "pcs"},
        ]

        resp = self.client.post(
            "/api/prompt-to-products/",
            {"prompt": "Add 5 kilo banana and popcorn for movie night"},
            format="json",
        )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual(len(data["extracted_items"]), 2)
        self.assertEqual(len(data["mapped"]), 2)

        first = data["mapped"][0]
        self.assertEqual(first["requested"]["name"], "banana")
        self.assertEqual(first["requested"]["quantity"], 5)
        self.assertEqual(first["requested"]["unit"], "kg")
        self.assertTrue(len(first["matches"]) >= 1)
        self.assertEqual(first["matches"][0]["name"], "Banana")

    def test_prompt_to_products_requires_prompt(self):
        resp = self.client.post("/api/prompt-to-products/", {}, format="json")
        self.assertEqual(resp.status_code, 400)
