import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0004_alter_promptsuggestion_expires_at"),
    ]

    operations = [
        migrations.CreateModel(
            name="Tenant",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="TenantApiKey",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(blank=True, default="", max_length=255)),
                ("key_prefix", models.CharField(db_index=True, max_length=16)),
                ("key_hash", models.CharField(max_length=128)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                (
                    "tenant",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="api_keys", to="products.tenant"),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("key_prefix",), name="uniq_tenant_api_key_prefix"),
                ],
            },
        ),
        migrations.CreateModel(
            name="ExternalProduct",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("platform", models.CharField(max_length=64)),
                ("external_product_id", models.CharField(max_length=128)),
                ("external_variant_id", models.CharField(blank=True, default="", max_length=128)),
                ("name", models.CharField(max_length=512)),
                ("sku", models.CharField(blank=True, default="", max_length=128)),
                ("price", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("currency", models.CharField(blank=True, default="", max_length=8)),
                ("payload", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "tenant",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="external_products", to="products.tenant"),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("tenant", "platform", "external_product_id", "external_variant_id"),
                        name="uniq_tenant_platform_external_product_variant",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="PromptIntent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("prompt", models.TextField()),
                ("location", models.CharField(blank=True, default="", max_length=255)),
                ("event_type", models.CharField(blank=True, default="general", max_length=64)),
                ("payload", models.JSONField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "tenant",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="prompt_intents", to="products.tenant"),
                ),
            ],
        ),
        migrations.CreateModel(
            name="PromptIntentLine",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("requested_name", models.CharField(max_length=512)),
                ("quantity", models.DecimalField(decimal_places=2, default=1, max_digits=12)),
                ("unit", models.CharField(default="pcs", max_length=16)),
                ("external_product_id", models.CharField(blank=True, default="", max_length=128)),
                ("external_variant_id", models.CharField(blank=True, default="", max_length=128)),
                ("matched_name", models.CharField(blank=True, default="", max_length=512)),
                ("match_score", models.DecimalField(blank=True, decimal_places=4, max_digits=6, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "intent",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lines", to="products.promptintent"),
                ),
            ],
        ),
    ]
