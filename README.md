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

- This endpoint requires a logged-in user.
- It does not add anything to cart directly. It returns a `suggestion_id` and `requires_confirmation: true`.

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

### 3) Confirm and add to cart

Endpoint: `POST /api/cart/confirm-add/`

Use the `suggestion_id` from `/api/prompt-to-products/` and send the final selections that the user confirmed.

Request body:

```json
{
  "suggestion_id": "<uuid>",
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

Response shape (example):

```json
{
  "cart_id": 1,
  "added": [
    {"product_id": 1, "name": "Banana", "quantity": "5.00", "unit": "kg"}
  ]
}
```

## Environment variables

LLM extraction uses Groq's OpenAI-compatible endpoint.

- `GROQ_API_KEY`: required for LLM extraction

