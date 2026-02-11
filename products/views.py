from rest_framework.decorators import api_view
from rest_framework.response import Response
from difflib import SequenceMatcher
from decimal import Decimal

from django.utils import timezone

from .models import Product, Cart, CartItem, PromptSuggestion
from .llm import extract_items, extract_items_with_quantities


def _tokenize(text: str):
    return [t for t in (text or "").lower().split() if t]


def _similarity(a: str, b: str) -> float:
    a = (a or "").lower().strip()
    b = (b or "").lower().strip()
    if not a or not b:
        return 0.0

    if a in b:
        return 1.0

    ratio = SequenceMatcher(None, a, b).ratio()
    ta = set(_tokenize(a))
    tb = set(_tokenize(b))
    jaccard = (len(ta & tb) / len(ta | tb)) if (ta | tb) else 0.0
    return (0.7 * ratio) + (0.3 * jaccard)


def _match_products(items, per_item_limit: int = 3, min_score: float = 0.55):
    products = list(Product.objects.all())
    out = []

    for it in items:
        name = (it or {}).get("name") if isinstance(it, dict) else None
        if not name:
            continue

        scored = []
        for p in products:
            s = _similarity(name, p.name)
            if s >= min_score:
                scored.append((s, p))

        scored.sort(key=lambda x: x[0], reverse=True)
        matches = []
        for s, p in scored[: max(0, per_item_limit)]:
            matches.append({
                "id": p.id,
                "name": p.name,
                "price": str(p.price),
                "score": round(float(s), 4),
            })

        out.append({
            "requested": it,
            "matches": matches,
        })

    return out


@api_view(['POST'])
def search_products(request):
    prompt = request.data.get("prompt")

    if not prompt:
        return Response({"error": "Prompt required"}, status=400)

    items = extract_items(prompt)

    products = Product.objects.filter(name__icontains="").all()

    matched = []

    for item in items:
        qs = Product.objects.filter(name__icontains=item)
        for p in qs:
            matched.append({
                "id": p.id,
                "name": p.name,
                "price": str(p.price)
            })

    return Response({
        "extracted_items": items,
        "products": matched
    })


@api_view(['POST'])
def prompt_to_products(request):
    prompt = request.data.get("prompt")
    per_item_limit = request.data.get("per_item_limit", 3)

    if not request.user or not request.user.is_authenticated:
        return Response({"error": "Authentication required"}, status=401)

    if not prompt:
        return Response({"error": "Prompt required"}, status=400)

    try:
        per_item_limit = int(per_item_limit)
    except Exception:
        per_item_limit = 3

    extracted = extract_items_with_quantities(prompt)
    mapped = _match_products(extracted, per_item_limit=per_item_limit)

    matched_products_map = {}
    for row in mapped:
        requested = row.get("requested") or {}
        matches = row.get("matches") or []
        if not matches:
            continue

        best = matches[0]
        product_id = best.get("id")
        unit = requested.get("unit", "pcs")
        try:
            qty = float(requested.get("quantity", 1))
        except Exception:
            qty = 1

        key = f"{product_id}::{unit}"
        if key not in matched_products_map:
            matched_products_map[key] = {
                "product": best,
                "quantity": qty,
                "unit": unit,
                "requested_name": requested.get("name"),
            }
        else:
            matched_products_map[key]["quantity"] = float(matched_products_map[key].get("quantity", 0)) + qty

    return Response({
        "prompt": prompt,
        "extracted_items": extracted,
        "mapped": mapped,
        "matched_products": list(matched_products_map.values()),
        "requires_confirmation": True,
        "suggestion_id": str(
            PromptSuggestion.objects.create(
                user=request.user,
                prompt=prompt,
                payload={
                    "extracted_items": extracted,
                    "mapped": mapped,
                    "matched_products": list(matched_products_map.values()),
                },
            ).id
        ),
    })


@api_view(['POST'])
def confirm_add_to_cart(request):
    if not request.user or not request.user.is_authenticated:
        return Response({"error": "Authentication required"}, status=401)

    suggestion_id = request.data.get("suggestion_id")
    selections = request.data.get("selections")

    if not suggestion_id:
        return Response({"error": "suggestion_id required"}, status=400)
    if not isinstance(selections, list) or not selections:
        return Response({"error": "selections must be a non-empty array"}, status=400)

    try:
        suggestion = PromptSuggestion.objects.get(id=suggestion_id, user=request.user)
    except PromptSuggestion.DoesNotExist:
        return Response({"error": "Invalid suggestion_id"}, status=404)

    if suggestion.used_at is not None:
        return Response({"error": "Suggestion already used"}, status=400)
    if suggestion.expires_at and suggestion.expires_at < timezone.now():
        return Response({"error": "Suggestion expired"}, status=400)

    payload = suggestion.payload or {}
    allowed = set()
    for mp in payload.get("matched_products", []) or []:
        p = (mp or {}).get("product") or {}
        pid = p.get("id")
        if pid is not None:
            allowed.add(int(pid))

    if not allowed:
        return Response({"error": "No matched products available for confirmation"}, status=400)

    cart, _ = Cart.objects.get_or_create(user=request.user)

    added = []
    for sel in selections:
        if not isinstance(sel, dict):
            continue

        product_id = sel.get("product_id")
        unit = sel.get("unit", "pcs")
        qty_raw = sel.get("quantity", 1)

        if product_id is None:
            continue

        try:
            product_id_int = int(product_id)
        except Exception:
            return Response({"error": f"Invalid product_id: {product_id}"}, status=400)

        if product_id_int not in allowed:
            return Response({"error": f"product_id not allowed for this suggestion: {product_id_int}"}, status=400)

        try:
            qty = Decimal(str(qty_raw))
        except Exception:
            qty = Decimal("1")

        if qty <= 0:
            continue

        try:
            product = Product.objects.get(id=product_id_int)
        except Product.DoesNotExist:
            return Response({"error": f"Product not found: {product_id_int}"}, status=404)

        item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            unit=unit,
            defaults={"quantity": qty},
        )
        if not created:
            item.quantity = Decimal(str(item.quantity)) + qty
            item.save(update_fields=["quantity", "updated_at"])

        added.append({
            "product_id": product.id,
            "name": product.name,
            "quantity": str(item.quantity),
            "unit": item.unit,
        })

    suggestion.used_at = timezone.now()
    suggestion.save(update_fields=["used_at"])

    return Response({
        "cart_id": cart.id,
        "added": added,
    })