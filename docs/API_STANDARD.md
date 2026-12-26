# API Standard

Rules for every FinC HTTP endpoint. An endpoint that needs an exception states it in its own
documentation; otherwise this file wins.

## Transport and format

- HTTPS only. The API rejects plain HTTP at the proxy.
- JSON in UTF-8. Requests with a body send `Content-Type: application/json`; clients send
  `Accept: application/json`.
- Base path is `/api/v1`. Paths are lower case, have no trailing slash, and use hyphens between
  words. JSON fields use snake_case.
- Dates are `YYYY-MM-DD`. Timestamps are RFC 3339 in UTC.
- Request bodies are limited to 1 MB of JSON. Uploads have their own limit in the uploads section.

## Authentication

- Every endpoint except `/health`, `/ready`, `/api/v1/auth/status`, `/api/v1/auth/setup`,
  `/api/v1/auth/login`, and `/api/v1/auth/refresh` requires
  `Authorization: Bearer <access token>`.
- A missing, expired, or invalid token returns `401` with `WWW-Authenticate: Bearer`.
- Access tokens live 15 minutes; the client refreshes with its refresh token.
- Tokens never appear in a URL, a log line, or an error message.

## URLs

- Resources are plural nouns: `/transactions`, `/accounts`, `/split-groups`.
- Book-scoped resources are nested under their book, at most two levels deep:
  `/api/v1/books/{book_id}/transactions/{transaction_id}`.
- Private user resources are not nested under a book: `/api/v1/accounts/{account_id}/balance`,
  `/api/v1/net-worth`, `/api/v1/fx-rates`, `/api/v1/broker-accounts/{broker_account_id}`.
- Account billing settings and statements are private account resources under
  `/api/v1/accounts/{account_id}/billing` and `/api/v1/accounts/{account_id}/statements`. Credit card
  profiles and rebate rules are private user resources under `/api/v1/credit-cards/{account_id}` and
  `/api/v1/credit-cards/{account_id}/rebate-rules`. Credit card endpoints use the `ledger` error
  context.
- Deeper relations use a query filter instead of a deeper path, for example
  `/api/v1/books/{id}/transactions?account_id=...`.
- IDs in paths are UUID strings. Clients never send a numeric or slug identifier.
- Non-CRUD state changes use an action sub-path: `POST /accounts/{id}/archive`,
  `POST /budgets/{id}/close`. Actions never carry a request body unless they need parameters.
- Query parameters are snake_case and named after the field they filter: `account_id`, `category_id`,
  `from`, `to`, `type`, `tag`.
- Multi-value filters repeat the parameter: `?account_id=a&account_id=b`.
- Sorting uses `sort` with a comma-separated list and a leading `-` for descending:
  `?sort=-date,created_at`.
- Free-text search uses `q` on endpoints that document it.

## Methods

| Method            | Use                    | Success                                         |
| ----------------- | ---------------------- | ----------------------------------------------- |
| `GET` collection  | list                   | `200` with `items` and `next_cursor`            |
| `GET` resource    | read                   | `200` with the resource                         |
| `POST` collection | create                 | `201` with the resource and a `Location` header |
| `PATCH` resource  | change editable fields | `200` with the resource                         |
| `DELETE` resource | void or archive        | `204` with no body                              |

- `PUT` is not used. Replacing a resource is a delete and a create in the domain's own terms.
- `PATCH` changes only the fields present in the body. A field set to `null` clears a nullable field.
- `PATCH` never changes money, account, or date. Those changes create a reversal and a replacement
  transaction, and `DELETE` on a financial row records a void rather than removing the row.
- `DELETE` on master data such as an account or contact archives it (`archived_at`), so history still
  resolves.
- `POST` with a client UUID that already exists returns `200` with the existing resource instead of
  creating a duplicate.
- `HEAD` and `OPTIONS` are handled by the framework and are not part of the contract.

## Request bodies

- Unknown fields are rejected with `422`, so a typo cannot silently drop data.
- Required fields missing, wrong types, and failed constraints produce `422` with
  `params.errors`, one entry per field.
- The server never accepts a field the resource does not define, including `created_at`, `id` on
  update, and computed totals.

## Responses

- A single resource is the object itself, with no wrapper.
- A collection is `items` plus `next_cursor`.
- `201` includes a `Location` header pointing at the new resource.
- `204` has no body.
- Every response field is always present; a nullable field is `null` when unset. Fields are never
  omitted conditionally.
- Money and quantities are strings, with a separate currency or crypto asset code field.
- IDs are UUID strings.
- Clients ignore unknown fields so new fields can be added without a version change.

Example resource:

```json
{
    "id": "018f4f2e-...",
    "date": "2026-01-31",
    "description": "Lunch",
    "amount": "-10.00",
    "currency": "USD"
}
```

Example collection:

```json
{
    "items": [
        {
            "id": "018f4f2e-...",
            "date": "2026-01-31",
            "description": "Lunch",
            "amount": "-10.00",
            "currency": "USD"
        }
    ],
    "next_cursor": "MjAyNi0wMS0zMXwwMTg..."
}
```

## Pagination

- `limit` is the page size. Default 50, maximum 200.
- `cursor` is a string the client received as `next_cursor`. It marks where the previous page ended.
- `next_cursor` is `null` on the last page.
- The cursor is opaque: clients store and send it back, but never parse, build, or compare it.
- Transaction lists sort by `-date,-created_at` and encode those values plus `id` in the cursor, so
  inserting a row does not shift the next page.
- Small configuration lists that fit in one screen may use `limit` and `offset` instead of a cursor.

```
GET /api/v1/books/{id}/transactions?limit=50
GET /api/v1/books/{id}/transactions?limit=50&cursor=MjAyNi0wMS0zMXwwMTg...
```

## Errors

Every failure uses one shape:

```json
{
    "error": {
        "code": "auth.invalid_credentials",
        "message": "Incorrect email or password",
        "params": {}
    }
}
```

Validation failures use the same shape:

```json
{
    "error": {
        "code": "validation_error",
        "message": "Invalid request",
        "params": {
            "errors": [
                {
                    "loc": ["body", "email"],
                    "msg": "value is not a valid email address",
                    "type": "value_error"
                }
            ]
        }
    }
}
```

- `code` is `context.reason`, lower snake case, and never changes once released. Contexts are
  `auth`, `book`, `ledger`, `fx`, `splits`, `portfolio`, `marketdata`, `reporting`, and `system`.
- `message` is an English fallback for logs and unknown clients. Clients never parse it.
- `params` holds the values a client inserts into its own translated string. It is empty when the
  message has no variables.
- The HTTP status says what class of failure occurred; `code` says which one.

| Status | Use                                                                             |
| ------ | ------------------------------------------------------------------------------- |
| `400`  | malformed request the client should fix                                         |
| `401`  | missing, expired, or invalid access token; sent with `WWW-Authenticate: Bearer` |
| `403`  | the caller is a member but the role is insufficient                             |
| `404`  | unknown resource, or a book or private account the caller cannot access         |
| `405`  | method not allowed on this resource                                             |
| `409`  | state conflict, such as setup already completed                                 |
| `413`  | request body or upload too large                                                |
| `415`  | unsupported media type                                                          |
| `422`  | schema validation failed; `params.errors` lists the fields                      |
| `429`  | rate limited; `Retry-After` states the delay                                    |
| `500`  | unexpected server error; no internal detail in the body                         |
| `503`  | a dependency is unavailable, such as PostgreSQL or the queue; retry later       |

`502` and `504` come from the reverse proxy, not from the API. `410` and `412` are not used:
financial rows are voided rather than removed, and write concurrency uses idempotency keys rather
than ETags. A book or private account the caller cannot access returns `404`, not `403`, so its
existence is not revealed; `403` is reserved for a book member whose role does not permit the
action.

Localization is client-side: the server returns `code` and `params`, and the Flutter client maps the
code to a string in its ARB files. The server never returns localized prose.

## Idempotency

- Transactions and accounts accept a client-generated UUID. A repeated UUID returns the existing
  resource instead of creating a duplicate.
- Other `POST` requests accept an `Idempotency-Key` header. A replay with the same key and body
  returns the first response; a replay with a different body returns `409`.
- Keys are retained for 24 hours.

## Rate limits

- Login, registration, and password reset are rate limited per IP and per email.
- Other endpoints may be limited per token when a client misbehaves.
- A limited request returns `429` with `Retry-After` in seconds. Clients wait at least that long
  before retrying.

## Caching

- Authenticated responses send `Cache-Control: no-store`.
- ETags and conditional requests are not used; write concurrency relies on idempotency keys.

## Uploads

- Attachments use `multipart/form-data` with one file per request.
- Maximum size is 10 MB. Allowed types are `image/jpeg`, `image/png`, and `application/pdf`.
- The response is an attachment resource with its own `id`, `content_type`, and `size`.

## Long-running work

When an operation cannot finish within the request timeout, the endpoint returns `202` with an
operation resource:

```json
{ "id": "...", "status": "running", "resource": "/api/v1/books/.../imports/..." }
```

The client polls `GET /api/v1/operations/{id}` until `status` is `succeeded` or `failed`. This
applies to imports and exports, not to ordinary CRUD.

## Versioning and compatibility

- The major version is in the path: `/api/v1`.
- Within a version, adding a field, endpoint, or error code is compatible.
- Removing or renaming a field, changing a type, changing a status code, or changing semantics needs
  a new major version.
- Deprecated fields stay for at least one minor release and are marked `deprecated` in OpenAPI.
- Enum values may be added; clients must tolerate unknown values instead of failing.

## OpenAPI and the generated client

- Operation ids are stable and come from the route name.
- The Dart client is generated from OpenAPI and never hand-edited.
- Regenerate the client in the same change that modifies the contract.
