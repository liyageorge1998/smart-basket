from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .llm import extract_items_with_quantities
from .models import ExternalProduct, PromptIntent, PromptIntentLine, TenantApiKey


@dataclass
class _TenantAuth:
    tenant_id: int


def _get_bearer_token(request) -> str | None:
    auth = request.META.get("HTTP_AUTHORIZATION") or ""
    parts = auth.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def _require_tenant(request) -> _TenantAuth | Response:
    token = _get_bearer_token(request)
    if not token:
        return Response({"error": "Missing Authorization: Bearer <TENANT_API_KEY>"}, status=401)

    # Expected format: sb_<prefix>_<secret>
    prefix = None
    try:
        parts = token.split("_")
        if len(parts) >= 3:
            prefix = parts[1]
    except Exception:
        prefix = None

    if not prefix:
        return Response({"error": "Invalid API key"}, status=401)

    try:
        key_obj = TenantApiKey.objects.select_related("tenant").get(key_prefix=prefix, revoked_at__isnull=True)
    except TenantApiKey.DoesNotExist:
        return Response({"error": "Invalid API key"}, status=401)

    if not key_obj.matches(token):
        return Response({"error": "Invalid API key"}, status=401)

    return _TenantAuth(tenant_id=key_obj.tenant_id)


@api_view(["POST"])
def catalog_upsert(request):
    auth = _require_tenant(request)
    if isinstance(auth, Response):
        return auth

    platform = (request.data.get("platform") or "").strip().lower()
    items = request.data.get("items")

    if not platform:
        return Response({"error": "platform required"}, status=400)
    if not isinstance(items, list) or not items:
        return Response({"error": "items must be a non-empty array"}, status=400)

    upserted = 0
    errors: list[dict[str, Any]] = []

    with transaction.atomic():
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                errors.append({"index": idx, "error": "item must be an object"})
                continue

            external_product_id = str(it.get("external_product_id") or "").strip()
            external_variant_id = str(it.get("external_variant_id") or "").strip()
            name = str(it.get("name") or it.get("title") or "").strip()
            sku = str(it.get("sku") or "").strip()
            currency = str(it.get("currency") or "").strip()
            raw_price = it.get("price")

            if not external_product_id or not name:
                errors.append({"index": idx, "error": "external_product_id and name are required"})
                continue

            price = None
            if raw_price not in (None, ""):
                try:
                    price = Decimal(str(raw_price))
                except Exception:
                    errors.append({"index": idx, "error": "invalid price"})
                    continue

            payload = it.get("payload")
            if payload is None:
                payload = {}
            if not isinstance(payload, dict):
                errors.append({"index": idx, "error": "payload must be an object"})
                continue

            ExternalProduct.objects.update_or_create(
                tenant_id=auth.tenant_id,
                platform=platform,
                external_product_id=external_product_id,
                external_variant_id=external_variant_id,
                defaults={
                    "name": name,
                    "sku": sku,
                    "price": price,
                    "currency": currency,
                    "payload": payload,
                },
            )
            upserted += 1

    return Response({"upserted": upserted, "errors": errors})


@api_view(["POST"])
def catalog_delete(request):
    auth = _require_tenant(request)
    if isinstance(auth, Response):
        return auth

    platform = (request.data.get("platform") or "").strip().lower()
    external_product_id = str(request.data.get("external_product_id") or "").strip()
    external_variant_id = str(request.data.get("external_variant_id") or "").strip()

    if not platform:
        return Response({"error": "platform required"}, status=400)
    if not external_product_id:
        return Response({"error": "external_product_id required"}, status=400)

    qs = ExternalProduct.objects.filter(
        tenant_id=auth.tenant_id,
        platform=platform,
        external_product_id=external_product_id,
    )
    if external_variant_id:
        qs = qs.filter(external_variant_id=external_variant_id)

    deleted, _ = qs.delete()
    return Response({"deleted": deleted})


def _match_external_products(tenant_id: int, platform: str, extracted_items, per_item_limit: int = 3):
    products = list(
        ExternalProduct.objects.filter(tenant_id=tenant_id, platform=platform)
        .only("id", "name", "external_product_id", "external_variant_id", "price", "currency")
        .order_by("id")
    )

    # Reuse existing matching logic by creating lightweight objects with a .name attribute
    class _P:
        def __init__(self, p: ExternalProduct):
            self.id = p.id
            self.name = p.name
            self.price = p.price
            self.external_product_id = p.external_product_id
            self.external_variant_id = p.external_variant_id
            self.currency = p.currency

    proxy = [_P(p) for p in products]

    # Replace match entries using ExternalProduct fields
    # _match_products currently matches against Product.objects.all(); we need a custom match routine.
    # To keep changes minimal, we rerun matching using the same similarity scoring used by _match_products.
    # Implemented inline to avoid modifying existing endpoints.
    from .views import _similarity  # local import to avoid circular import issues

    out = []
    for it in extracted_items:
        name = (it or {}).get("name") if isinstance(it, dict) else None
        if not name:
            continue

        scored = []
        for p in proxy:
            s = _similarity(name, p.name)
            if s >= 0.55:
                scored.append((s, p))

        scored.sort(key=lambda x: x[0], reverse=True)
        matches = []
        for s, p in scored[: max(0, per_item_limit)]:
            matches.append(
                {
                    "external_product_id": p.external_product_id,
                    "external_variant_id": p.external_variant_id,
                    "name": p.name,
                    "price": str(p.price) if p.price is not None else None,
                    "currency": p.currency,
                    "score": round(float(s), 4),
                }
            )

        out.append({"requested": it, "matches": matches})

    return out


@api_view(["POST"])
def prompt_to_intent(request):
    auth = _require_tenant(request)
    if isinstance(auth, Response):
        return auth

    prompt = request.data.get("prompt")
    platform = (request.data.get("platform") or "").strip().lower()
    per_item_limit = request.data.get("per_item_limit", 3)
    location = request.data.get("location", "")
    event_type = request.data.get("event_type", "general")

    if not platform:
        return Response({"error": "platform required"}, status=400)
    if not prompt:
        return Response({"error": "Prompt required"}, status=400)

    try:
        per_item_limit = int(per_item_limit)
    except Exception:
        per_item_limit = 3

    extracted = extract_items_with_quantities(prompt)
    mapped = _match_external_products(auth.tenant_id, platform, extracted, per_item_limit=per_item_limit)

    lines = []
    for row in mapped:
        requested = row.get("requested") or {}
        matches = row.get("matches") or []

        requested_name = str(requested.get("name") or "").strip()
        unit = requested.get("unit", "pcs")
        try:
            qty = Decimal(str(requested.get("quantity", 1)))
        except Exception:
            qty = Decimal("1")

        best = matches[0] if matches else None
        if isinstance(best, dict):
            external_product_id = str(best.get("external_product_id") or "")
            external_variant_id = str(best.get("external_variant_id") or "")
            matched_name = str(best.get("name") or "")
            score = best.get("score")
        else:
            external_product_id = ""
            external_variant_id = ""
            matched_name = ""
            score = None

        lines.append(
            {
                "requested_name": requested_name,
                "quantity": str(qty),
                "unit": unit,
                "external_product_id": external_product_id,
                "external_variant_id": external_variant_id,
                "matched_name": matched_name,
                "match_score": score,
                "matches": matches,
            }
        )

    payload = {
        "extracted_items": extracted,
        "mapped": mapped,
        "lines": lines,
    }

    with transaction.atomic():
        intent = PromptIntent.objects.create(
            tenant_id=auth.tenant_id,
            prompt=prompt,
            location=location or "",
            event_type=event_type or "general",
            payload=payload,
        )

        for ln in lines:
            if not ln.get("requested_name"):
                continue

            try:
                qty = Decimal(str(ln.get("quantity", "1")))
            except Exception:
                qty = Decimal("1")

            score = ln.get("match_score")
            dec_score = None
            if score is not None:
                try:
                    dec_score = Decimal(str(score))
                except Exception:
                    dec_score = None

            PromptIntentLine.objects.create(
                intent=intent,
                requested_name=str(ln.get("requested_name")),
                quantity=qty,
                unit=str(ln.get("unit") or "pcs"),
                external_product_id=str(ln.get("external_product_id") or ""),
                external_variant_id=str(ln.get("external_variant_id") or ""),
                matched_name=str(ln.get("matched_name") or ""),
                match_score=dec_score,
            )

    return Response({"intent_id": str(intent.id), "lines": lines})


@api_view(["POST"])
def intent_confirmed(request):
    auth = _require_tenant(request)
    if isinstance(auth, Response):
        return auth

    intent_id = request.data.get("intent_id")
    if not intent_id:
        return Response({"error": "intent_id required"}, status=400)

    try:
        intent = PromptIntent.objects.get(id=intent_id, tenant_id=auth.tenant_id)
    except PromptIntent.DoesNotExist:
        return Response({"error": "Invalid intent_id"}, status=404)

    if intent.confirmed_at is None:
        intent.confirmed_at = timezone.now()
        intent.save(update_fields=["confirmed_at"])

    return Response({"intent_id": str(intent.id), "confirmed_at": intent.confirmed_at.isoformat()})
