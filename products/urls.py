from django.urls import path
from .views import search_products

urlpatterns = [
    path("search-products/", search_products),
]