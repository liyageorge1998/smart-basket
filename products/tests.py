from unittest.mock import patch

from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from .models import Product, CartItem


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

        User = get_user_model()
        self.user = User.objects.create_user(username="u1", password="pass1234")

        Product.objects.create(name="Banana", description="", price="10.00")
        Product.objects.create(name="Popcorn", description="", price="25.00")
        Product.objects.create(name="Milk", description="", price="30.00")

    @patch("products.views.extract_items_with_quantities")
    def test_prompt_to_products_allows_anonymous_and_returns_token(self, mock_extract):
        mock_extract.return_value = [
            {"name": "banana", "quantity": 5, "unit": "kg"},
        ]

        resp = self.client.post(
            "/api/prompt-to-products/",
            {"prompt": "Add 5 kilo banana"},
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("suggestion_token", data)
        self.assertTrue(data["suggestion_token"])

    @patch("products.views.extract_items_with_quantities")
    def test_prompt_to_products_returns_matches_with_quantities(self, mock_extract):
        self.client.force_authenticate(user=self.user)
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
        self.assertIn("matched_products", data)
        self.assertEqual(len(data["matched_products"]), 2)

        first = data["mapped"][0]
        self.assertEqual(first["requested"]["name"], "banana")
        self.assertEqual(first["requested"]["quantity"], 5)
        self.assertEqual(first["requested"]["unit"], "kg")
        self.assertTrue(len(first["matches"]) >= 1)
        self.assertEqual(first["matches"][0]["name"], "Banana")

        flat = data["matched_products"][0]
        self.assertIn("product", flat)
        self.assertIn("quantity", flat)
        self.assertIn("unit", flat)

        self.assertIn("suggestion_id", data)
        self.assertTrue(data["suggestion_id"])

    @patch("products.views.extract_items_with_quantities")
    def test_confirm_add_to_cart_anonymous_uses_session_cart(self, mock_extract):
        mock_extract.return_value = [
            {"name": "banana", "quantity": 5, "unit": "kg"},
        ]

        resp1 = self.client.post(
            "/api/prompt-to-products/",
            {"prompt": "Add 5 kilo banana"},
            format="json",
        )
        self.assertEqual(resp1.status_code, 200)
        suggestion_token = resp1.json()["suggestion_token"]
        banana = Product.objects.get(name="Banana")

        resp2 = self.client.post(
            "/api/cart/confirm-add/",
            {
                "suggestion_token": suggestion_token,
                "selections": [
                    {"product_id": banana.id, "quantity": 5, "unit": "kg"},
                ],
            },
            format="json",
        )

        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertEqual(data2.get("mode"), "session")
        self.assertEqual(CartItem.objects.count(), 0)
        self.assertTrue(isinstance(data2.get("cart"), list))

    @patch("products.views.extract_items_with_quantities")
    def test_confirm_add_to_cart_adds_items(self, mock_extract):
        self.client.force_authenticate(user=self.user)
        mock_extract.return_value = [
            {"name": "banana", "quantity": 5, "unit": "kg"},
        ]

        resp1 = self.client.post(
            "/api/prompt-to-products/",
            {"prompt": "Add 5 kilo banana"},
            format="json",
        )
        self.assertEqual(resp1.status_code, 200)
        suggestion_id = resp1.json()["suggestion_id"]
        banana = Product.objects.get(name="Banana")

        resp2 = self.client.post(
            "/api/cart/confirm-add/",
            {
                "suggestion_id": suggestion_id,
                "selections": [
                    {"product_id": banana.id, "quantity": 5, "unit": "kg"},
                ],
            },
            format="json",
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(CartItem.objects.count(), 1)
        item = CartItem.objects.first()
        self.assertEqual(item.product_id, banana.id)
        self.assertEqual(item.unit, "kg")
        self.assertEqual(str(item.quantity), "5.00")

    def test_prompt_to_products_requires_prompt(self):
        resp = self.client.post("/api/prompt-to-products/", {}, format="json")
        self.assertEqual(resp.status_code, 400)
