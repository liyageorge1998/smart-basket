# Shopify Integration

This guide explains how to configure the **Shopify** integration in Smart Basket and import products into Smart Basket.

## Where to configure

Open:

- `/smart-basket/integrations/?platform=shopify`

## Required settings

### Shopify store base URL

- Field: `Shopify store base URL`
- Stored as: `TenantIntegration.api_base_url`

This must be the **Admin REST API base** (including version), for example:

- `https://your-store.myshopify.com/admin/api/2024-01`

Smart Basket will call:

- `{base}/products.json`

### Access token

- Field: `Access token`
- Stored encrypted via: `TenantIntegration.set_token(...)`

Smart Basket sends the header:

- `X-Shopify-Access-Token: <token>`

## Import behavior

When you click **Import products**:

- Smart Basket calls:
  - `GET {base}/products.json?limit=<limit>`
- Pagination:
  - Smart Basket follows the `Link` response header when it contains `rel="next"`.
- It stops when any of the following happens:
  - Response is not HTTP 200
  - Response `products` array is empty
  - It reaches `Max pages (safety cap)`

## Data written to the database

Imported products are stored/updated in:

- `ExternalProduct` rows with:
  - `platform = "shopify"`
  - `external_product_id = <Shopify product id>`
  - `payload = <raw JSON product object>`

`sku` is populated from the first variant (if present).

## Shopify permissions

Your token must have permission to read products. The exact permission depends on whether you’re using a Custom App / private app / Admin API access token.

## Troubleshooting

- If you get **"Shopify access token is required"**:
  - Save the token first, then run import.
- If you get **"Import failed (HTTP 401/403)"**:
  - Verify the token is valid and has product read access.
  - Verify the base URL includes `/admin/api/<version>`.
- If you get **"Import failed (HTTP 404)"**:
  - Verify the base URL is correct and ends with the API version (example above).
