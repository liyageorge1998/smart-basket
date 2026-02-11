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
  ]
}
```

## Environment variables

LLM extraction uses Groq's OpenAI-compatible endpoint.

- `GROQ_API_KEY`: required for LLM extraction

