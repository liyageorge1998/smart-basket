from django.urls import path
from .views import search_products, prompt_to_products, confirm_add_to_cart

urlpatterns = [
    path("search-products/", search_products),
    path("prompt-to-products/", prompt_to_products),
    path("cart/confirm-add/", confirm_add_to_cart),
]