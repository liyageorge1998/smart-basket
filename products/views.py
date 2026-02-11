from rest_framework.decorators import api_view
from rest_framework.response import Response
from difflib import SequenceMatcher

from .models import Product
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

    if not prompt:
        return Response({"error": "Prompt required"}, status=400)

    try:
        per_item_limit = int(per_item_limit)
    except Exception:
        per_item_limit = 3

    extracted = extract_items_with_quantities(prompt)
    mapped = _match_products(extracted, per_item_limit=per_item_limit)

    return Response({
        "prompt": prompt,
        "extracted_items": extracted,
        "mapped": mapped,
    })