from django.urls import path

from .saas_views import (
    catalog_delete,
    catalog_upsert,
    intent_confirmed,
    prompt_to_intent,
)

urlpatterns = [
    path("catalog/upsert/", catalog_upsert),
    path("catalog/delete/", catalog_delete),
    path("prompt-to-intent/", prompt_to_intent),
    path("events/intent-confirmed/", intent_confirmed),
]
