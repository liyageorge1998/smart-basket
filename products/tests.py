from unittest.mock import patch

from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from .models import (
    CartItem,
    ExternalProduct,
    MerchantProfile,
    Product,
    PromptIntent,
    Tenant,
    TenantApiKey,
    TenantIntegration,
)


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


@override_settings(
    DATABASES={
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }
)
class SaaSV1Tests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.tenant = Tenant.objects.create(name="t1")
        _, self.api_key = TenantApiKey.create_key(self.tenant, name="default")

        Product.objects.create(name="Banana", description="", price="10.00")

    def _auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.api_key}"}

    def test_saas_requires_api_key(self):
        resp = self.client.post("/v1/catalog/upsert/", {}, format="json")
        self.assertEqual(resp.status_code, 401)

    def test_catalog_upsert_and_prompt_to_intent(self):
        resp1 = self.client.post(
            "/v1/catalog/upsert/",
            {
                "platform": "shopify",
                "items": [
                    {
                        "external_product_id": "p1",
                        "external_variant_id": "v1",
                        "name": "Banana",
                        "sku": "SKU1",
                        "price": "10.00",
                        "currency": "INR",
                        "payload": {"handle": "banana"},
                    }
                ],
            },
            format="json",
            **self._auth(),
        )
        self.assertEqual(resp1.status_code, 200)
        self.assertEqual(ExternalProduct.objects.count(), 1)

        with patch("products.saas_views.extract_items_with_quantities") as mock_extract:
            mock_extract.return_value = [{"name": "banana", "quantity": 2, "unit": "kg"}]

            resp2 = self.client.post(
                "/v1/prompt-to-intent/",
                {"platform": "shopify", "prompt": "Add 2 kg banana"},
                format="json",
                **self._auth(),
            )

        self.assertEqual(resp2.status_code, 200)
        data = resp2.json()
        self.assertIn("intent_id", data)
        self.assertIn("lines", data)
        self.assertEqual(len(data["lines"]), 1)
        self.assertEqual(data["lines"][0]["external_product_id"], "p1")
        self.assertEqual(data["lines"][0]["external_variant_id"], "v1")
        self.assertEqual(PromptIntent.objects.count(), 1)

        intent_id = data["intent_id"]
        resp3 = self.client.post(
            "/v1/events/intent-confirmed/",
            {"intent_id": intent_id},
            format="json",
            **self._auth(),
        )
        self.assertEqual(resp3.status_code, 200)
        intent = PromptIntent.objects.get(id=intent_id)
        self.assertIsNotNone(intent.confirmed_at)


@override_settings(
    DATABASES={
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }
)
class DashboardIntegrationsTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_creates_tenant_and_merchant_profile(self):
        resp = self.client.post(
            "/smart-basket/register/",
            {"username": "m1", "password1": "pass1234", "password2": "pass1234"},
            follow=False,
        )
        self.assertEqual(resp.status_code, 302)

        User = get_user_model()
        user = User.objects.get(username="m1")
        prof = MerchantProfile.objects.get(user=user)
        self.assertIsNotNone(prof.tenant)

    @patch("products.smart_basket_views.requests.get")
    def test_akinon_import_upserts_external_products(self, mock_get):
        User = get_user_model()
        user = User.objects.create_user(username="m2", password="pass1234")
        tenant = Tenant.objects.create(name="t-m2")
        MerchantProfile.objects.create(user=user, tenant=tenant)

        self.client.force_login(user)

        # Save config
        resp1 = self.client.post(
            "/smart-basket/integrations/",
            {
                "action": "save",
                "api_base_url": "https://stgbkf.lulumea.com/api/i1/products/",
                "auth_header_name": "Authorization",
                "auth_scheme": "Token",
                "token": "t1",
            },
        )
        self.assertEqual(resp1.status_code, 200)
        self.assertTrue(TenantIntegration.objects.filter(tenant=tenant, platform="akinon").exists())

        # Mock API pages
        mock_get.side_effect = [
            type(
                "R",
                (),
                {
                    "status_code": 200,
                    "content": b"x",
                    "json": lambda self: {
                        "count": 2,
                        "next": None,
                        "previous": None,
                        "results": [
                            {"id": 1, "name": "P1", "sku": "S1", "is_active": True},
                            {"id": 2, "name": "P2", "sku": "S2", "is_active": True},
                        ],
                    },
                },
            )(),
            type(
                "R",
                (),
                {
                    "status_code": 200,
                    "content": b"x",
                    "json": lambda self: {"count": 2, "next": None, "previous": None, "results": []},
                },
            )(),
        ]

        resp2 = self.client.post(
            "/smart-basket/integrations/",
            {"action": "import", "limit": "2", "max_pages": "2"},
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(ExternalProduct.objects.filter(tenant=tenant, platform="akinon").count(), 2)
