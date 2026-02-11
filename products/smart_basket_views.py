from __future__ import annotations

import csv
from urllib.parse import quote
from datetime import datetime, timedelta
from typing import Optional, Tuple

from django.db.models import Count, F
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek, TruncYear
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import PromptSuggestion, PromptSuggestionItem


def _require_auth(request):
    if not request.user or not request.user.is_authenticated:
        return False
    return True


def _login_redirect(request):
    next_path = quote(getattr(request, "get_full_path", lambda: request.path)())
    return redirect(f"/smart-basket/login/?next={next_path}")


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
