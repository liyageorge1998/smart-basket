from __future__ import annotations

import base64
import hashlib
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone

try:
    from cryptography.fernet import Fernet, InvalidToken
except ModuleNotFoundError:  # pragma: no cover
    Fernet = None

    class InvalidToken(Exception):
        pass


def _default_expires_at():
    return timezone.now() + timedelta(minutes=15)


_FERNET = None


def _get_fernet() -> Fernet:
    global _FERNET
    if _FERNET is not None:
        return _FERNET

    if Fernet is None:
        raise RuntimeError("cryptography is not installed")

    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    _FERNET = Fernet(key)
    return _FERNET


class Product(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return self.name


class Cart(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cart")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit = models.CharField(max_length=10, default="pcs")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cart", "product", "unit"], name="uniq_cart_product_unit"),
        ]


class PromptSuggestion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="prompt_suggestions")
    prompt = models.TextField()
    location = models.CharField(max_length=255, blank=True, default="")
    event_type = models.CharField(max_length=64, blank=True, default="general")
    payload = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_default_expires_at)
    used_at = models.DateTimeField(null=True, blank=True)


class PromptSuggestionItem(models.Model):
    suggestion = models.ForeignKey(PromptSuggestion, on_delete=models.CASCADE, related_name="items")
    item_name = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit = models.CharField(max_length=10, default="pcs")
    matched_product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL)
    match_score = models.DecimalField(max_digits=6, decimal_places=4, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Tenant(models.Model):
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class TenantApiKey(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="api_keys")
    name = models.CharField(max_length=255, blank=True, default="")
    key_prefix = models.CharField(max_length=16, db_index=True)
    key_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["key_prefix"], name="uniq_tenant_api_key_prefix"),
        ]

    def is_active(self) -> bool:
        return self.revoked_at is None

    def matches(self, raw_key: str) -> bool:
        return check_password(raw_key, self.key_hash)

    @classmethod
    def create_key(cls, tenant: Tenant, name: str = "") -> tuple["TenantApiKey", str]:
        prefix = uuid.uuid4().hex[:8]
        secret = uuid.uuid4().hex + uuid.uuid4().hex
        raw_key = f"sb_{prefix}_{secret}"
        obj = cls.objects.create(
            tenant=tenant,
            name=name or "",
            key_prefix=prefix,
            key_hash=make_password(raw_key),
        )
        return obj, raw_key


class ExternalProduct(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="external_products")
    platform = models.CharField(max_length=64)
    external_product_id = models.CharField(max_length=128)
    external_variant_id = models.CharField(max_length=128, blank=True, default="")
    name = models.CharField(max_length=512)
    sku = models.CharField(max_length=128, blank=True, default="")
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=8, blank=True, default="")
    payload = models.JSONField(blank=True, default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "platform", "external_product_id", "external_variant_id"],
                name="uniq_tenant_platform_external_product_variant",
            ),
        ]


class PromptIntent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="prompt_intents")
    prompt = models.TextField()
    location = models.CharField(max_length=255, blank=True, default="")
    event_type = models.CharField(max_length=64, blank=True, default="general")
    payload = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)


class PromptIntentLine(models.Model):
    intent = models.ForeignKey(PromptIntent, on_delete=models.CASCADE, related_name="lines")
    requested_name = models.CharField(max_length=512)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit = models.CharField(max_length=16, default="pcs")
    external_product_id = models.CharField(max_length=128, blank=True, default="")
    external_variant_id = models.CharField(max_length=128, blank=True, default="")
    matched_name = models.CharField(max_length=512, blank=True, default="")
    match_score = models.DecimalField(max_digits=6, decimal_places=4, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class MerchantProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="merchant_profile")
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="merchants")
    created_at = models.DateTimeField(auto_now_add=True)


class TenantIntegration(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="integrations")
    platform = models.CharField(max_length=64)
    api_base_url = models.URLField(max_length=1000, blank=True, default="")
    auth_header_name = models.CharField(max_length=128, blank=True, default="Authorization")
    auth_scheme = models.CharField(max_length=32, blank=True, default="Token")
    token_encrypted = models.TextField(blank=True, default="")
    last_imported_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "platform"], name="uniq_tenant_platform_integration"),
        ]

    def set_token(self, raw_token: str) -> None:
        if not raw_token:
            self.token_encrypted = ""
            return
        if Fernet is None:
            self.token_encrypted = raw_token
            return
        f = _get_fernet()
        self.token_encrypted = f.encrypt(raw_token.encode("utf-8")).decode("utf-8")

    def get_token(self) -> str:
        if not self.token_encrypted:
            return ""
        if Fernet is None:
            return self.token_encrypted
        f = _get_fernet()
        try:
            return f.decrypt(self.token_encrypted.encode("utf-8")).decode("utf-8")
        except InvalidToken:
            return ""