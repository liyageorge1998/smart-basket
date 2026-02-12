from django.core.management.base import BaseCommand, CommandError

from products.models import Tenant, TenantApiKey


class Command(BaseCommand):
    help = "Create a Tenant and API key (prints the raw key once)."

    def add_arguments(self, parser):
        parser.add_argument("--tenant-name", required=True)
        parser.add_argument("--key-name", default="default")

    def handle(self, *args, **options):
        tenant_name = (options.get("tenant_name") or "").strip()
        key_name = (options.get("key_name") or "").strip()

        if not tenant_name:
            raise CommandError("--tenant-name is required")

        tenant, _ = Tenant.objects.get_or_create(name=tenant_name)
        _, raw_key = TenantApiKey.create_key(tenant=tenant, name=key_name or "default")

        self.stdout.write(self.style.SUCCESS(f"tenant_id={tenant.id}"))
        self.stdout.write(self.style.SUCCESS(f"api_key={raw_key}"))
