from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import Product
from .llm import extract_items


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