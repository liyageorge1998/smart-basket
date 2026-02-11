from django.urls import path
from .views import search_products, prompt_to_products

urlpatterns = [
    path("search-products/", search_products),
    path("prompt-to-products/", prompt_to_products),
]