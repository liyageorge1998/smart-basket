from django.contrib import admin

from .models import (
    ExternalProduct,
    MerchantProfile,
    PromptIntent,
    PromptIntentLine,
    Tenant,
    TenantApiKey,
    TenantIntegration,
)

# Register your models here.


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "created_at")
    search_fields = ("name",)


@admin.register(TenantApiKey)
class TenantApiKeyAdmin(admin.ModelAdmin):
    list_display = ("id", "tenant", "name", "key_prefix", "created_at", "revoked_at")
    list_filter = ("revoked_at",)
    search_fields = ("name", "key_prefix", "tenant__name")


@admin.register(ExternalProduct)
class ExternalProductAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "tenant",
        "platform",
        "external_product_id",
        "external_variant_id",
        "name",
        "sku",
        "price",
        "currency",
        "updated_at",
    )
    list_filter = ("platform", "currency")
    search_fields = ("name", "sku", "external_product_id", "external_variant_id", "tenant__name")


@admin.register(PromptIntent)
class PromptIntentAdmin(admin.ModelAdmin):
    list_display = ("id", "tenant", "event_type", "created_at", "confirmed_at")
    list_filter = ("event_type",)
    search_fields = ("prompt", "tenant__name")


@admin.register(PromptIntentLine)
class PromptIntentLineAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "intent",
        "requested_name",
        "quantity",
        "unit",
        "external_product_id",
        "external_variant_id",
        "matched_name",
        "match_score",
        "created_at",
    )
    search_fields = ("requested_name", "matched_name", "external_product_id", "external_variant_id")


@admin.register(MerchantProfile)
class MerchantProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "tenant", "created_at")
    search_fields = ("user__username", "tenant__name")


@admin.register(TenantIntegration)
class TenantIntegrationAdmin(admin.ModelAdmin):
    list_display = ("id", "tenant", "platform", "api_base_url", "last_imported_at", "updated_at")
    list_filter = ("platform",)
    search_fields = ("tenant__name", "api_base_url")
