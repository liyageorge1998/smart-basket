# smart-basket
Smart Basket with the help of AI

## APIs

Base path: `http://localhost:8000/api/`

### 1) Search products from a prompt (names only)

Endpoint: `POST /api/search-products/`

Request body:

```json
{
  "prompt": "milk bread eggs"
}
```

Example:

```bash
curl -X POST http://localhost:8000/api/search-products/ \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"milk bread eggs"}'
```

### 2) Prompt to products (structured items with quantities)

Endpoint: `POST /api/prompt-to-products/`

This endpoint extracts grocery items (with `quantity` + `unit`) and then tries to map them to `Product` entries in the database.

Authentication:

- For **testing**, this endpoint can be called **without login**.
- It does not add anything to cart directly. It returns `requires_confirmation: true`.
- If the request is **authenticated**, it returns a DB-backed `suggestion_id` (used by `/api/cart/confirm-add/`).
- If the request is **anonymous**, it returns a short-lived `suggestion_token` (15 minutes) and stores the suggestion in the server-side session.
- Anonymous flow requires the client to keep the same **session cookie** between step 1 (prompt-to-products) and step 2 (confirm-add).

Request body:

```json
{
  "prompt": "Add 5 kilo banana",
  "per_item_limit": 3
}
```

Example prompts:

- **Night film snacks**

  `Add to my cart item that is needed for a night film evening snacks`

- **Monthly groceries**

  `Add grocery items needed to home for 1 month for a family of 5`

- **Direct quantity + unit**

  `Add 5 kilo banana`

Example:

```bash
curl -X POST http://localhost:8000/api/prompt-to-products/ \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Add 5 kilo banana"}'
```

Response shape (example):

```json
{
  "prompt": "Add 5 kilo banana",
  "extracted_items": [
    {"name": "banana", "quantity": 5, "unit": "kg"}
  ],
  "mapped": [
    {
      "requested": {"name": "banana", "quantity": 5, "unit": "kg"},
      "matches": [
        {"id": 1, "name": "Banana", "price": "10.00", "score": 0.98}
      ]
    }
  ],
  "matched_products": [
    {
      "product": {"id": 1, "name": "Banana", "price": "10.00", "score": 0.98},
      "quantity": 5.0,
      "unit": "kg",
      "requested_name": "banana"
    }
  ],
  "requires_confirmation": true,
  "suggestion_id": "<uuid>"
}
```

Anonymous response shape (example):

```json
{
  "prompt": "Add 5 kilo banana",
  "extracted_items": [
    {"name": "banana", "quantity": 5, "unit": "kg"}
  ],
  "mapped": [
    {
      "requested": {"name": "banana", "quantity": 5, "unit": "kg"},
      "matches": [
        {"id": 1, "name": "Banana", "price": "10.00", "score": 0.98}
      ]
    }
  ],
  "matched_products": [
    {
      "product": {"id": 1, "name": "Banana", "price": "10.00", "score": 0.98},
      "quantity": 5.0,
      "unit": "kg",
      "requested_name": "banana"
    }
  ],
  "requires_confirmation": true,
  "suggestion_token": "<signed-token>"
}
```

### 3) Confirm and add to cart

Endpoint: `POST /api/cart/confirm-add/`

Use the `suggestion_id` (authenticated flow) or `suggestion_token` (anonymous testing flow) from `/api/prompt-to-products/` and send the final selections that the user confirmed.

Request body:

```json
{
  "suggestion_id": "<uuid>",
  "selections": [
    {"product_id": 1, "quantity": 5, "unit": "kg"}
  ]
}
```

Anonymous testing request body:

```json
{
  "suggestion_token": "<signed-token>",
  "selections": [
    {"product_id": 1, "quantity": 5, "unit": "kg"}
  ]
}
```

Example:

```bash
curl -X POST http://localhost:8000/api/cart/confirm-add/ \
  -H 'Content-Type: application/json' \
  -d '{"suggestion_id":"<uuid>","selections":[{"product_id":1,"quantity":5,"unit":"kg"}]}'
```

Anonymous testing example (session cookie required between requests):

```bash
curl -X POST http://localhost:8000/api/cart/confirm-add/ \
  -H 'Content-Type: application/json' \
  -d '{"suggestion_token":"<signed-token>","selections":[{"product_id":1,"quantity":5,"unit":"kg"}]}'
```

Response shape (example):

```json
{
  "cart_id": 1,
  "added": [
    {"product_id": 1, "name": "Banana", "quantity": "5.00", "unit": "kg"}
  ]
}
```

Anonymous session response shape (example):

```json
{
  "added": [
    {"product_id": 1, "quantity": "5", "unit": "kg"}
  ],
  "cart": [
    {"product_id": 1, "quantity": "5", "unit": "kg"}
  ],
  "mode": "session"
}
```

## Environment variables

LLM extraction uses Groq's OpenAI-compatible endpoint.

- `GROQ_API_KEY`: required for LLM extraction

## Smart Basket dashboard (non-admin)

Dashboard URLs:

- `http://127.0.0.1:8000/smart-basket/` (redirects to dashboard)
- `http://127.0.0.1:8000/smart-basket/dashboard/`
- `http://127.0.0.1:8000/smart-basket/report/`

Auth URLs:

- `http://127.0.0.1:8000/smart-basket/login/`
- `http://127.0.0.1:8000/smart-basket/register/`
- `http://127.0.0.1:8000/smart-basket/logout/`

## Integrations

- **Akinon**: `docs/integrations/akinon.md`
- **Shopify**: `docs/integrations/shopify.md`

Access control:

- Requires a logged-in user.
- Staff users (`is_staff=true`) can see analytics across all users (common dashboard).
- Non-staff users only see analytics for their own prompts.

### Dashboard analytics logic (how numbers are computed)

Data sources:

- Dashboard analytics are computed from DB rows in:
  - `PromptSuggestion` (one row per prompt run)
  - `PromptSuggestionItem` (one row per extracted item)

Who appears in the dashboard:

- `PromptSuggestion` is created when `/api/prompt-to-products/` is called by an **authenticated** user.
- In the current **anonymous testing flow**, `/api/prompt-to-products/` stores data in the session and returns `suggestion_token`.
  - That session-only data is **not persisted** to `PromptSuggestion`, so it will **not** show up in the dashboard.

Scoping (common vs per-user):

- If the logged-in user is **staff** (`is_staff=True`), analytics query `PromptSuggestion.objects.all()` (common dashboard).
- If the logged-in user is **not staff**, analytics are filtered to `PromptSuggestion.user = request.user`.

Conversion rate:

- `total_prompts` = count of filtered `PromptSuggestion` rows.
- `confirmed_prompts` = count of filtered `PromptSuggestion` rows where `used_at` is **not null**.
- `conversion_rate` = `(confirmed_prompts / total_prompts) * 100` (0 if total is 0).

When is a prompt considered “confirmed”:

- In the authenticated flow, `POST /api/cart/confirm-add/` sets `PromptSuggestion.used_at = now()` after adding items to the DB cart.
- In the anonymous testing flow, confirm-add uses a **session cart** and does not update any DB `PromptSuggestion`, so it will not affect conversion rate.

Other dashboard charts:

- Top prompts: `PromptSuggestion` grouped by `prompt` (count desc).
- Top items:
  - By product: `PromptSuggestionItem` grouped by `matched_product__name` (count desc)
  - By item: `PromptSuggestionItem` grouped by `item_name` (count desc)
- Time-series: `PromptSuggestion.created_at` truncated to day/week/month/year and counted.

Filters (supported as query params on APIs and report downloads):

- `start=YYYY-MM-DD`
- `end=YYYY-MM-DD`
- `location=<string>`
- `event_type=<string>`

Analytics JSON endpoints (used by the dashboard page):

- `GET /smart-basket/api/overview/`
- `GET /smart-basket/api/top-prompts/?limit=10`
- `GET /smart-basket/api/top-items/?by=product|item&limit=10`
- `GET /smart-basket/api/timeseries/?group_by=day|week|month|year`

CSV downloads:

- `GET /smart-basket/report/download/top-prompts/`
- `GET /smart-basket/report/download/top-items/?by=product`
- `GET /smart-basket/report/download/top-items/?by=item`

## Multi-client SaaS integration (Option 1: cart intent)

Goal:

- Run Smart Basket as a standalone 3rd-party SaaS used by multiple merchants/clients.
- Integrate into platforms like Shopify, WooCommerce, Magento, BigCommerce.
- Smart Basket returns a **cart intent** (matched product identifiers + quantities). The merchant platform is responsible for actually adding items to cart using its own customer session/auth.

### Tenant authentication (API key)

- Each merchant/client is a `tenant`.
- Each tenant gets an API key.
- Platform plugins/apps call Smart Basket with:

```http
Authorization: Bearer <TENANT_API_KEY>
```

Recommendation:

- Store API keys hashed (similar to passwords).
- Support key rotation.
- Do not expose the tenant API key to browser JavaScript. The platform plugin/app backend should call Smart Basket.

SaaS quickstart (local):

1) Run migrations

```bash
python manage.py migrate
```

2) Create a tenant + API key (prints the raw key once)

```bash
python manage.py create_tenant_apikey --tenant-name "Demo Store" --key-name "default"
```

3) Use the printed `api_key` as `TENANT_API_KEY` in calls to `/v1/*`.

### Dashboard: Integrations (Akinon import)

The dashboard now includes an **Integrations** page for merchant-scoped platform configuration:

- URL: `/smart-basket/integrations/`
- Current supported importer: **Akinon Commerce Cloud** (product catalog)

You can configure:

- `Products API URL` (example: `https://<host>/api/i1/products/`)
- `Auth header name` (default `Authorization`)
- `Auth scheme` (default `Token` or `Bearer` depending on your API)
- `Token` (stored encrypted at rest when `cryptography` is installed; otherwise stored as plaintext as a development fallback)

Then click **Import products**.

Import behavior:

- Uses pagination parameters `?limit=<N>&page=<P>`.
- Upserts into `ExternalProduct` scoped to the merchant's `Tenant` with `platform="akinon"`.
- Uses Akinon fields:
  - `external_product_id` = `id`
  - `name` = `name`
  - `sku` = `sku` (fallback `base_code`)
  - Full product JSON is stored into `payload`.

### Catalog strategy (sync into Smart Basket DB)

Default approach:

- Sync merchant catalog into Smart Basket (DB/index) for fast fuzzy matching.
- Smart Basket stores a lightweight searchable index per tenant (example fields):
  - `external_product_id`
  - `external_variant_id` (Shopify/BigCommerce)
  - `name/title`, `sku`, `barcode`, `brand`, `category`, `tags`

Sync patterns:

- Full sync on installation/onboarding.
- Incremental sync via webhooks when supported.
- Periodic resync as a safety net.

### Cart intent flow (recommended)

1) Platform plugin/app backend calls Smart Basket to interpret the prompt.
2) Smart Basket returns `intent_id` + `lines[]` containing product identifiers and quantities.
3) Platform plugin/app uses platform-native APIs (and customer session) to add to cart.
4) Platform plugin/app notifies Smart Basket that the intent was successfully applied (for conversion analytics).

### Suggested SaaS endpoints (high level)

These are the SaaS endpoints under `/v1/`:

- `POST /v1/prompt-to-intent/`
  - Request: `{ "prompt": "...", "location": "...", "event_type": "..." }`
  - Response: `{ "intent_id": "...", "lines": [ ... ] }`

- `POST /v1/events/intent-confirmed/`
  - Request: `{ "intent_id": "..." }`
  - Effect: marks the intent/prompt as confirmed (drives conversion rate)

- Catalog sync endpoints (optional, depending on connector design)
  - `POST /v1/catalog/upsert/` (batch upsert products/variants)
  - `POST /v1/catalog/delete/` (remove by external id)

Example: catalog upsert

```bash
curl -X POST http://localhost:8000/v1/catalog/upsert/ \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <TENANT_API_KEY>' \
  -d '{
    "platform": "shopify",
    "items": [
      {
        "external_product_id": "p1",
        "external_variant_id": "v1",
        "name": "Banana",
        "sku": "SKU1",
        "price": "10.00",
        "currency": "INR",
        "payload": {"handle": "banana"}
      }
    ]
  }'
```

Example: prompt to intent

```bash
curl -X POST http://localhost:8000/v1/prompt-to-intent/ \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <TENANT_API_KEY>' \
  -d '{"platform":"shopify","prompt":"Add 2 kg banana"}'
```

Example: intent confirmed

```bash
curl -X POST http://localhost:8000/v1/events/intent-confirmed/ \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <TENANT_API_KEY>' \
  -d '{"intent_id":"<intent_id>"}'
```

### Conversion rate in SaaS mode

- `total_prompts`: count of tenant prompt runs/intents created.
- `confirmed_prompts`: count where the platform reported a successful add-to-cart (intent confirmed).
- `conversion_rate`: `(confirmed_prompts / total_prompts) * 100`.

### Platform connector responsibilities

- **Shopify**: App + OAuth + catalog sync + storefront/admin UI + add-to-cart using Shopify cart APIs.
- **WooCommerce**: WP plugin + credentials + catalog sync + add-to-cart using Woo cart.
- **Magento**: Module + token management + catalog sync + add-to-cart using Magento cart APIs.
- **BigCommerce**: App + OAuth + catalog sync + add-to-cart using BigCommerce cart APIs.
- **Akeneo**: catalog source (PIM) used for sync/indexing; cart still happens in commerce platform.

