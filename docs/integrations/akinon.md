# Akinon Integration

This guide explains how to configure the **Akinon Commerce Cloud** integration in Smart Basket and import products into Smart Basket.

## Where to configure

Open:

- `/smart-basket/integrations/?platform=akinon`

## Required settings

### Products API URL

- Field: `Products API URL`
- Stored as: `TenantIntegration.api_base_url`
- Expected to be the Akinon products endpoint that returns JSON with a `results` array.

Example:

- `https://<your-domain>/api/i1/products/`

### Authentication

- Fields:
  - `Auth header name` (default: `Authorization`)
  - `Auth scheme` (default: `Token`)
  - `Token`

Smart Basket sends the header:

- `<auth_header_name>: <auth_scheme> <token>`

Examples:

- `Authorization: Token <token>`
- `Authorization: Bearer <token>`

## Import behavior

When you click **Import products**:

- Smart Basket calls the Products API with query params:
  - `limit`
  - `page`
- It stops when any of the following happens:
  - Response is not HTTP 200
  - Response `results` is empty
  - It reaches `Max pages (safety cap)`

## Data written to the database

Imported products are stored/updated in:

- `ExternalProduct` rows with:
  - `platform = "akinon"`
  - `external_product_id = <Akinon product id>`
  - `payload = <raw JSON product object>`

## Troubleshooting

- If you get **"Token is required"**:
  - Save the token first, then run import.
- If you get **"Import failed (HTTP XXX)"**:
  - Check the API URL, token, and whether your API expects a different header/scheme.
