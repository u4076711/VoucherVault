# VoucherVault extension API (v1)

The browser extension talks to VoucherVault through a small JSON API under
`/api/v1/`. It is separate from the older `/api/get/stats` endpoint, which
still uses the admin-wide token from **Admin → App settings**.

## Authentication

Create a personal token under **Account → API Tokens**, then send it in every
request:

```
Authorization: Bearer vv_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

* VoucherVault stores only a SHA-256 hash of each token.
* A missing, wrong, expired or revoked token returns `401` with a
  `WWW-Authenticate: Bearer` header.
* A token can only see the owner's items and items shared with the owner.
  Any other item returns `404`.
* Logging in to the website does **not** authenticate API calls.
* Each token may make `API_RATE_LIMIT_PER_MINUTE` requests per minute
  (environment variable, default `60`, `0` disables it). Further requests
  return `429` with a `Retry-After` header.
* The time and IP address of the last request are shown on the API Tokens page.

## CORS

CORS headers are added only to `/api/v1/` requests coming from browser
extension origins (`chrome-extension://…`, `moz-extension://…`). Normal web
pages on other sites cannot read the API.

## Endpoints

In the examples below, set `VAULT=http://localhost:8000` and `TOKEN=vv_…` first.

### `GET /api/v1/me`
Checks the token, and is used by the extension's "Test connection" button.

```bash
curl -H "Authorization: Bearer $TOKEN" $VAULT/api/v1/me
```
```json
{"id": 1, "username": "alice", "token_name": "Chrome", "token_expires_at": "2027-02-17T22:10:00+00:00"}
```

### `GET /api/v1/shops`
One row per shop that has active items (unused, not expired). The response contains **no codes**.
The extension downloads this list and matches the current website locally,
so the URL you're browsing is never sent to the server.

```json
{"shops": [{"issuer": "Amazon", "logo_slug": "amazon.co.uk", "count": 2}]}
```

### `GET /api/v1/items?shop=<issuer or domain>`
Active items. `shop` matches the issuer name (case-insensitive) or the logo
domain (`amazon` matches `amazon.co.uk`). The list does not include codes.

```json
{"items": [{"id": "6f1c…", "name": "Amazon gift card", "issuer": "Amazon",
  "balance": "37.50", "currency": "GBP", "expiry_date": "2027-01-18",
  "value_type": "money", "is_owner": true, "shared_with_me": false, "...": "..."}]}
```

### `GET /api/v1/items/<id>`
A single item, including `redeem_code`, `pin`, `code_type` and
`code_image_base64` (a PNG of the barcode or QR code).

### `POST /api/v1/items/<id>/spend`
Records a spend. This creates a negative transaction, exactly like adding one in the web app.

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"amount": "12.50", "description": "Amazon order"}' \
     $VAULT/api/v1/items/<id>/spend
```

| Status | Meaning |
|--------|---------|
| `201` | Recorded. Body: `{"transaction_id", "amount", "balance", "currency", "is_used"}` |
| `400` | Amount is not a positive number with at most 2 decimals, the body is not JSON, or the item is not a money voucher |
| `403` | The item is shared with you; only the owner can spend from it |
| `404` | The item doesn't exist or you can't access it |
| `409` | The amount is more than the balance (the body includes the current `balance`), or the item is already used |

The spend runs in a database transaction with a row lock
(`select_for_update`), so two spends at the same moment cannot take the
balance below zero. Spending the full balance marks the item as used.
