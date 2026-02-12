from __future__ import annotations

import csv
from urllib.parse import quote
from datetime import datetime, timedelta
from typing import Optional, Tuple

import requests
from django.db.models import Count, F
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek, TruncYear
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import (
    ExternalProduct,
    MerchantProfile,
    PromptSuggestion,
    PromptSuggestionItem,
    Tenant,
    TenantIntegration,
)


def _require_auth(request):
    if not request.user or not request.user.is_authenticated:
        return False
    return True


def _login_redirect(request):
    next_path = quote(getattr(request, "get_full_path", lambda: request.path)())
    return redirect(f"/smart-basket/login/?next={next_path}")


def _get_tenant_for_request(request) -> Tenant:
    prof = getattr(request.user, "merchant_profile", None)
    if prof is not None:
        return prof.tenant

    tenant = Tenant.objects.create(name=f"{request.user.username}")
    MerchantProfile.objects.create(user=request.user, tenant=tenant)
    return tenant


def _scoped_suggestions_qs(request):
    qs = PromptSuggestion.objects.all()
    if _require_auth(request) and getattr(request.user, "is_staff", False):
        return qs
    if _require_auth(request):
        return qs.filter(user=request.user)
    return qs.none()


def _parse_date_range(request) -> Tuple[Optional[datetime], Optional[datetime]]:
    start_s = request.GET.get("start")
    end_s = request.GET.get("end")

    start = None
    end = None

    if start_s:
        try:
            start = datetime.strptime(start_s, "%Y-%m-%d")
            start = timezone.make_aware(start)
        except Exception:
            start = None

    if end_s:
        try:
            end = datetime.strptime(end_s, "%Y-%m-%d") + timedelta(days=1)
            end = timezone.make_aware(end)
        except Exception:
            end = None

    return start, end


def _apply_filters(qs, request):
    start, end = _parse_date_range(request)
    if start:
        qs = qs.filter(created_at__gte=start)
    if end:
        qs = qs.filter(created_at__lt=end)

    location = (request.GET.get("location") or "").strip()
    if location:
        qs = qs.filter(location__iexact=location)

    event_type = (request.GET.get("event_type") or "").strip()
    if event_type:
        qs = qs.filter(event_type__iexact=event_type)

    return qs


def smart_basket_login(request):
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            next_url = request.GET.get("next") or "/smart-basket/dashboard/"
            return redirect(next_url)
        return render(request, "smart_basket/login.html", {"error": "Invalid credentials"})

    return render(request, "smart_basket/login.html")


def smart_basket_register(request):
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password1 = request.POST.get("password1") or ""
        password2 = request.POST.get("password2") or ""

        if not username:
            return render(request, "smart_basket/register.html", {"error": "Username is required"})
        if password1 != password2:
            return render(request, "smart_basket/register.html", {"error": "Passwords do not match"})
        if len(password1) < 6:
            return render(request, "smart_basket/register.html", {"error": "Password too short"})

        User = get_user_model()
        if User.objects.filter(username=username).exists():
            return render(request, "smart_basket/register.html", {"error": "Username already exists"})

        user = User.objects.create_user(username=username, password=password1)
        tenant = Tenant.objects.create(name=username)
        MerchantProfile.objects.create(user=user, tenant=tenant)
        login(request, user)
        next_url = request.GET.get("next") or "/smart-basket/dashboard/"
        return redirect(next_url)

    return render(request, "smart_basket/register.html")


def smart_basket_logout(request):
    logout(request)
    return redirect("/smart-basket/login/")


def smart_basket_home(request):
    if not _require_auth(request):
        return _login_redirect(request)
    return redirect("/smart-basket/dashboard/")


def smart_basket_dashboard(request):
    if not _require_auth(request):
        return _login_redirect(request)
    return render(request, "smart_basket/dashboard.html")


def smart_basket_report(request):
    if not _require_auth(request):
        return _login_redirect(request)
    return render(request, "smart_basket/report.html")


def smart_basket_integrations(request):
    if not _require_auth(request):
        return _login_redirect(request)

    tenant = _get_tenant_for_request(request)

    platform = (request.GET.get("platform") or request.POST.get("platform") or "akinon").strip().lower()
    if platform not in {"akinon", "shopify"}:
        platform = "akinon"

    defaults = {
        "api_base_url": "",
        "auth_header_name": "Authorization",
        "auth_scheme": "Token",
    }
    if platform == "shopify":
        defaults = {
            "api_base_url": "",
            "auth_header_name": "X-Shopify-Access-Token",
            "auth_scheme": "",
        }

    integration, _ = TenantIntegration.objects.get_or_create(
        tenant=tenant,
        platform=platform,
        defaults=defaults,
    )

    msg = ""
    err = ""
    imported = 0
    upserted = 0

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()

        api_base_url = (request.POST.get("api_base_url") or "").strip()
        auth_header_name = (request.POST.get("auth_header_name") or integration.auth_header_name or "Authorization").strip()
        auth_scheme = (request.POST.get("auth_scheme") or integration.auth_scheme or "Token").strip()
        token = request.POST.get("token") or ""

        if platform == "shopify":
            auth_header_name = "X-Shopify-Access-Token"
            auth_scheme = ""

        if api_base_url:
            integration.api_base_url = api_base_url
        integration.auth_header_name = auth_header_name
        integration.auth_scheme = auth_scheme
        if token.strip():
            integration.set_token(token.strip())
        integration.save()

        if action == "save":
            msg = "Saved integration settings."

        if action == "import":
            if platform == "akinon":
                if not integration.api_base_url:
                    err = "Akinon products API URL is required."
                elif not integration.get_token():
                    err = "Token is required."
                else:
                    limit_s = request.POST.get("limit", "50")
                    max_pages_s = request.POST.get("max_pages", "5")
                    try:
                        limit = max(1, min(200, int(limit_s)))
                    except Exception:
                        limit = 50
                    try:
                        max_pages = max(1, min(100, int(max_pages_s)))
                    except Exception:
                        max_pages = 5

                    raw_token = integration.get_token()
                    header_val = raw_token
                    if integration.auth_scheme:
                        header_val = f"{integration.auth_scheme} {raw_token}".strip()

                    headers = {integration.auth_header_name: header_val}

                    for page in range(1, max_pages + 1):
                        resp = requests.get(
                            integration.api_base_url,
                            headers=headers,
                            params={"limit": limit, "page": page},
                            timeout=30,
                        )
                        if resp.status_code != 200:
                            err = f"Import failed (HTTP {resp.status_code})."
                            break

                        data = resp.json() if resp.content else {}
                        results = data.get("results") or []
                        if not isinstance(results, list) or not results:
                            break

                        for p in results:
                            if not isinstance(p, dict):
                                continue
                            if p.get("is_active") is False:
                                continue

                            external_product_id = str(p.get("id") or "").strip()
                            name = str(p.get("name") or "").strip()
                            sku = str(p.get("sku") or p.get("base_code") or "").strip()
                            if not external_product_id or not name:
                                continue

                            ExternalProduct.objects.update_or_create(
                                tenant=tenant,
                                platform="akinon",
                                external_product_id=external_product_id,
                                external_variant_id="",
                                defaults={
                                    "name": name,
                                    "sku": sku,
                                    "price": None,
                                    "currency": "",
                                    "payload": p,
                                },
                            )
                            upserted += 1

                        imported += len(results)
                        if len(results) < limit:
                            break

                    if not err:
                        integration.last_imported_at = timezone.now()
                        integration.save(update_fields=["last_imported_at", "updated_at"])
                        msg = f"Imported {imported} products. Upserted {upserted}."
            else:
                if not integration.api_base_url:
                    err = "Shopify API base URL is required."
                elif not integration.get_token():
                    err = "Shopify access token is required."
                else:
                    limit_s = request.POST.get("limit", "50")
                    max_pages_s = request.POST.get("max_pages", "5")
                    try:
                        limit = max(1, min(250, int(limit_s)))
                    except Exception:
                        limit = 50
                    try:
                        max_pages = max(1, min(100, int(max_pages_s)))
                    except Exception:
                        max_pages = 5

                    base = integration.api_base_url.rstrip("/")
                    url = f"{base}/products.json"
                    headers = {"X-Shopify-Access-Token": integration.get_token()}
                    next_url = None

                    for _ in range(max_pages):
                        if next_url:
                            resp = requests.get(next_url, headers=headers, timeout=30)
                        else:
                            resp = requests.get(url, headers=headers, params={"limit": limit}, timeout=30)

                        if resp.status_code != 200:
                            err = f"Import failed (HTTP {resp.status_code})."
                            break

                        data = resp.json() if resp.content else {}
                        products = data.get("products") or []
                        if not isinstance(products, list) or not products:
                            break

                        for p in products:
                            if not isinstance(p, dict):
                                continue
                            external_product_id = str(p.get("id") or "").strip()
                            name = str(p.get("title") or "").strip()
                            sku = ""
                            variants = p.get("variants") or []
                            if isinstance(variants, list) and variants:
                                v0 = variants[0] if isinstance(variants[0], dict) else {}
                                sku = str(v0.get("sku") or "").strip()
                            if not external_product_id or not name:
                                continue

                            ExternalProduct.objects.update_or_create(
                                tenant=tenant,
                                platform="shopify",
                                external_product_id=external_product_id,
                                external_variant_id="",
                                defaults={
                                    "name": name,
                                    "sku": sku,
                                    "price": None,
                                    "currency": "",
                                    "payload": p,
                                },
                            )
                            upserted += 1

                        imported += len(products)

                        link = resp.headers.get("Link") or resp.headers.get("link") or ""
                        if "rel=\"next\"" not in link:
                            next_url = None
                            break
                        next_part = None
                        for part in link.split(","):
                            if "rel=\"next\"" in part:
                                next_part = part
                                break
                        if not next_part:
                            next_url = None
                            break
                        next_url = next_part.split(";")[0].strip().strip("<>")

                    if not err:
                        integration.last_imported_at = timezone.now()
                        integration.save(update_fields=["last_imported_at", "updated_at"])
                        msg = f"Imported {imported} products. Upserted {upserted}."

    ctx = {
        "integration": integration,
        "active_platform": platform,
        "message": msg,
        "error": err,
        "tenant": tenant,
    }
    return render(request, "smart_basket/integrations.html", ctx)


def smart_basket_overview_api(request):
    if not _require_auth(request):
        return JsonResponse({"error": "Authentication required"}, status=401)

    qs = _apply_filters(_scoped_suggestions_qs(request), request)

    total = qs.count()
    confirmed = qs.exclude(used_at__isnull=True).count()
    conversion_rate = (confirmed / total) if total else 0

    top_locations = list(
        qs.exclude(location="")
        .values("location")
        .annotate(count=Count("id"))
        .order_by("-count")[:10]
    )

    top_events = list(
        qs.values("event_type")
        .annotate(count=Count("id"))
        .order_by("-count")[:10]
    )

    return JsonResponse(
        {
            "total_prompts": total,
            "confirmed_prompts": confirmed,
            "conversion_rate": round(conversion_rate * 100, 2),
            "top_locations": top_locations,
            "top_events": top_events,
        }
    )


def smart_basket_top_prompts_api(request):
    if not _require_auth(request):
        return JsonResponse({"error": "Authentication required"}, status=401)

    qs = _apply_filters(_scoped_suggestions_qs(request), request)
    limit = request.GET.get("limit", 10)
    try:
        limit = max(1, min(100, int(limit)))
    except Exception:
        limit = 10

    rows = list(
        qs.values("prompt")
        .annotate(count=Count("id"))
        .order_by("-count")[:limit]
    )

    return JsonResponse({"rows": rows})


def smart_basket_top_items_api(request):
    if not _require_auth(request):
        return JsonResponse({"error": "Authentication required"}, status=401)

    s_qs = _apply_filters(_scoped_suggestions_qs(request), request)
    item_qs = PromptSuggestionItem.objects.filter(suggestion__in=s_qs)

    limit = request.GET.get("limit", 10)
    try:
        limit = max(1, min(100, int(limit)))
    except Exception:
        limit = 10

    by = (request.GET.get("by") or "product").strip().lower()
    if by not in {"product", "item"}:
        by = "product"

    if by == "product":
        rows = list(
            item_qs.exclude(matched_product__isnull=True)
            .values(name=F("matched_product__name"))
            .annotate(count=Count("id"))
            .order_by("-count")[:limit]
        )
    else:
        rows = list(
            item_qs.values(name=F("item_name"))
            .annotate(count=Count("id"))
            .order_by("-count")[:limit]
        )

    return JsonResponse({"rows": rows, "by": by})


def smart_basket_timeseries_api(request):
    if not _require_auth(request):
        return JsonResponse({"error": "Authentication required"}, status=401)

    qs = _apply_filters(_scoped_suggestions_qs(request), request)

    group_by = (request.GET.get("group_by") or "day").strip().lower()
    if group_by == "week":
        trunc = TruncWeek("created_at")
    elif group_by == "month":
        trunc = TruncMonth("created_at")
    elif group_by == "year":
        trunc = TruncYear("created_at")
    else:
        group_by = "day"
        trunc = TruncDay("created_at")

    rows = (
        qs.annotate(bucket=trunc)
        .values("bucket")
        .annotate(count=Count("id"))
        .order_by("bucket")
    )

    labels = []
    values = []
    for r in rows:
        b = r.get("bucket")
        if b is None:
            continue
        labels.append(b.strftime("%Y-%m-%d"))
        values.append(r.get("count", 0))

    return JsonResponse({"group_by": group_by, "labels": labels, "values": values})


def _csv_response(filename: str):
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


def smart_basket_download_top_prompts(request):
    if not _require_auth(request):
        return JsonResponse({"error": "Authentication required"}, status=401)

    qs = _apply_filters(_scoped_suggestions_qs(request), request)
    resp = _csv_response("top_prompts.csv")
    writer = csv.writer(resp)
    writer.writerow(["prompt", "count"])

    rows = (
        qs.values("prompt")
        .annotate(count=Count("id"))
        .order_by("-count")
    )

    for r in rows:
        writer.writerow([r.get("prompt"), r.get("count")])

    return resp


def smart_basket_download_top_items(request):
    if not _require_auth(request):
        return JsonResponse({"error": "Authentication required"}, status=401)

    s_qs = _apply_filters(_scoped_suggestions_qs(request), request)
    item_qs = PromptSuggestionItem.objects.filter(suggestion__in=s_qs)

    by = (request.GET.get("by") or "product").strip().lower()
    if by not in {"product", "item"}:
        by = "product"

    resp = _csv_response(f"top_items_{by}.csv")
    writer = csv.writer(resp)
    writer.writerow(["name", "count"])

    if by == "product":
        rows = (
            item_qs.exclude(matched_product__isnull=True)
            .values("matched_product__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        for r in rows:
            writer.writerow([r.get("matched_product__name"), r.get("count")])
    else:
        rows = (
            item_qs.values("item_name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        for r in rows:
            writer.writerow([r.get("item_name"), r.get("count")])

    return resp
