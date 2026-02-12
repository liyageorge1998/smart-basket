from django.urls import path

from .smart_basket_views import (
    smart_basket_login,
    smart_basket_register,
    smart_basket_logout,
    smart_basket_home,
    smart_basket_dashboard,
    smart_basket_report,
    smart_basket_integrations,
    smart_basket_overview_api,
    smart_basket_top_prompts_api,
    smart_basket_top_items_api,
    smart_basket_timeseries_api,
    smart_basket_download_top_prompts,
    smart_basket_download_top_items,
)

urlpatterns = [
    path("", smart_basket_home),
    path("login/", smart_basket_login),
    path("register/", smart_basket_register),
    path("logout/", smart_basket_logout),
    path("dashboard/", smart_basket_dashboard),
    path("report/", smart_basket_report),
    path("integrations/", smart_basket_integrations),
    path("api/overview/", smart_basket_overview_api),
    path("api/top-prompts/", smart_basket_top_prompts_api),
    path("api/top-items/", smart_basket_top_items_api),
    path("api/timeseries/", smart_basket_timeseries_api),
    path("report/download/top-prompts/", smart_basket_download_top_prompts),
    path("report/download/top-items/", smart_basket_download_top_items),
]
