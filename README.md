# Supplier Stock & Order Reconciliation

A local-first Python and n8n MVP for comparing supplier availability and cost feeds with Shopify variant inventory, surfacing exceptions, reviewing proposed changes and safely applying explicitly approved updates.

The repository is designed as a practical e-commerce operations project. It includes a FastAPI service, SQLite for local use, PostgreSQL in Docker Compose, a React + Vite operator dashboard, sample CSV/XLSX feeds, automated tests and five n8n workflow exports. The original Streamlit dashboard remains as an optional legacy fallback. **CSV/XLSX ingestion and the local sample workflow are implemented.** Shopify requests are implemented behind optional credentials and mocked in tests, but have not been tested against a real store. Read the integration status and limitations below before using it with live inventory.

## Problem statement

Suppliers send inventory and cost updates in inconsistent spreadsheets. Operators manually normalize SKUs, compare on-hand counts, check open paid orders and decide whether to edit Shopify. Manual checks delay replenishment and create risks such as overselling, a stale feed being treated as current, duplicated SKUs, or supplier cost being mistaken for the retail selling price.

## Solution overview

The operator creates a supplier, imports a CSV or Excel feed, then starts reconciliation manually or with n8n. Python validates rows, retains the previous accepted supplier stock/cost for change detection, applies configured reserved quantities and safety buffers, and compares only exact or explicitly mapped SKUs. Findings are saved with severities and recommended actions. Inventory changes become approval requests. An operator can approve or reject them individually or in a group. The system previews approved actions without network writes by default. A separate explicit live path uses Shopify compare-and-swap and idempotency protections.

The default supplier safety buffer is configurable per supplier. A supplier row can override that buffer with a `Safety Stock` or `Safety Buffer` column. Supplier cost remains distinct from Shopify selling price. A proposed retail-price update must be entered separately, approved and explicitly enabled.

## Key features

- CSV and `.xlsx` ingestion, field normalization, row-level validation, size limits, duplicate file protection and import audit metadata.
- Exact SKU matching by default, persistent supplier-to-Shopify mappings and operator-managed aliases. Product names are never used for fuzzy matching.
- Supplier feed stock and cost change detection, Shopify inventory comparisons, price-change thresholds per supplier, missing/unknown SKU findings and stale/incomplete feed warnings.
- Available-stock calculation: `max(0, supplier stock - supplier row reserved - supplier reserved buffer - applicable safety stock)`.
- Paid, unfulfilled Shopify order checks against supplier availability and mapped SKUs. Potential shortages are flagged; orders are never modified, cancelled or refunded.
- Reviewable approval decisions with before/after values, decision actor/note, audit history, group decision API, dry-run execution and duplicate execution protection.
- Optional Shopify GraphQL Admin API reads and guarded inventory/price mutation methods. Inventory writes include compare-and-swap and an idempotency key.
- Responsive React screens for overview, suppliers and uploads, products, exceptions, approvals, orders and logs; CSV and Excel reports. API tokens are held in browser session storage, not embedded in the frontend bundle.
- Five n8n workflow JSON exports for imports, reconciliation, approvals, paid-order checks and daily summaries.

## Screenshots

These captures show the refreshed React + Vite dashboard with fictional seeded sample data. They are local/demo records, not a connection to a live Shopify store.

[Watch the English-narrated React dashboard walkthrough](docs/supplier-reconciliation-walkthrough.mp4) (about 30 seconds, 1280×720, 24 fps, 16:9). The generated voiceover WAV and transcript are included. To rebuild it locally with Chromium and FFmpeg, run `python scripts/build_demo_video.py`.

![Dashboard overview with supplier, product, exception and approval counts](docs/screenshots/dashboard-overview.webp)

![Supplier stock and Shopify inventory comparison](docs/screenshots/product-reconciliation.webp)

![Reconciliation exceptions, including an unmatched supplier SKU](docs/screenshots/reconciliation-exceptions.webp)

![Pending inventory changes and dry-run approval controls](docs/screenshots/approval-review.webp)

## Real-world use cases

A homewares retailer can detect that a supplier’s chair stock has fallen before shoppers place more orders. A multi-supplier store can map a supplier-specific code to the canonical Shopify SKU without relying on similar product names. An operator can review a supplier cost increase before deciding whether to change retail pricing. A daily job can identify paid orders whose items are no longer available from the supplier while leaving fulfilment decisions to staff.

## Architecture

```mermaid
flowchart LR
  Supplier[Supplier CSV / XLSX] --> Ingest[FastAPI upload + Python parser]
  Ingest --> DB[(SQLite local / PostgreSQL Compose)]
  DB --> Match[Exact SKU + explicit mapping]
  Shopify[Shopify Admin GraphQL API] --> Snapshot[Product, inventory, paid order reads]
  Snapshot --> DB
  Match --> Reconcile[Stock, cost, freshness and order checks]
  Reconcile --> Findings[Exceptions + approval requests]
  Findings --> UI[React operator dashboard]
  UI --> Decision[Approve / reject]
  Decision --> Gate{Approved + live flags enabled?}
  Gate -->|No| DryRun[Preview + audit log]
  Gate -->|Yes| ShopifyWrite[CAS/idempotent Shopify update]
  n8n[n8n schedules and webhooks] --> API[FastAPI endpoints]
  API --> DB
```

### End-to-end workflow

```mermaid
sequenceDiagram
  participant S as Supplier feed
  participant N as n8n / operator
  participant A as FastAPI + Python
  participant D as Database
  participant H as Shopify Admin API
  participant O as Operator dashboard
  S->>N: CSV or XLSX feed
  N->>A: Authenticated file upload
  A->>A: Parse, normalize, validate and hash
  A->>D: Store accepted rows and import audit
  N->>A: Start reconciliation
  A->>H: Read products, inventory and eligible paid orders (if configured)
  H-->>A: Shopify snapshots
  A->>A: Compare mapped SKUs, buffers, costs and orders
  A->>D: Findings and pending approvals
  O->>A: Review; approve or reject
  O->>A: Dry-run preview (default)
  A->>D: Record preview and audit
  O->>A: Explicit live apply after configuration
  A->>H: Idempotent inventory write with expected current quantity
  H-->>A: Result or stale-quantity error
  A->>D: Update outcome and audit log
```

## Technology stack

Python 3.11+, FastAPI, Pydantic Settings, SQLAlchemy 2, OpenPyXL, HTTPX, pytest, React, Vite, Lucide, SQLite, PostgreSQL 16, Docker Compose and n8n workflow exports. Streamlit and pandas remain for the optional legacy console. Shopify integration uses the Admin GraphQL API. The version defaults to `2026-10` and can be changed through `SHOPIFY_API_VERSION`; review Shopify’s versioning policy before each deployment.

## Repository structure

```text
app/                    API, settings, SQLAlchemy models and business logic
  adapters/             Shopify GraphQL adapter; unimplemented source extension points
  approvals/            Approval policy and deterministic update keys
  database/              Engine, sessions and schema initialization
  ingestion/              CSV/XLSX parsing and validation
  reconciliation/        Stock, price, SKU and order checks
frontend/                 React + Vite primary operator dashboard
dashboard/app.py          Optional legacy Streamlit console
n8n/                     Five importable workflow JSON exports
sample_data/              Fictional supplier feed, Excel counterpart and expected results
scripts/                  Demo seed, sample and workflow builders
tests/                    Unit and API integration tests using local data/mocks
docs/                     Architecture, database, Shopify, n8n and operations notes
```

## Database overview

The schema includes `suppliers`, `supplier_files`, `supplier_products`, `supplier_sku_mappings`, `shopify_variants`, `reconciliation_runs`, `exceptions`, `approval_requests`, `shopify_update_logs`, `orders` and `audit_logs`. Original supplier uploads are not retained. File hashes, import metadata and normalized source-row values are stored. Stored order fields are limited to order number, payment/fulfilment status, SKU and quantity; buyer personal information is not requested or stored. Models are initialized with SQLAlchemy `create_all`; this project does not include an Alembic migration history yet. See [database schema](docs/database_schema.md).

## Installation requirements

For local use, install Python 3.11+, pip, Node.js 20+ and npm. For containers, install Docker Engine and the Docker Compose plugin. n8n and a Shopify development store are optional.

### Local installation

```bash
git clone https://github.com/Anees99/supplier-stock-order-reconciliation.git
cd supplier-stock-order-reconciliation
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `API_AUTH_TOKEN` to a long random value. For example, generate one with `python -c 'import secrets; print(secrets.token_urlsafe(48))'` and paste it into `.env`. Leave Shopify credentials empty for the local demo. `DRY_RUN=true` and `ALLOW_PRICE_UPDATES=false` are intentionally conservative defaults.

Run the API and React development server in separate terminals. The Vite server proxies `/api` and `/health` requests to the local API:

```bash
uvicorn app.main:app --reload
```

```bash
cd frontend
npm ci
npm run dev
```

Open the dashboard at `http://localhost:5173`. Enter the `API_AUTH_TOKEN` from `.env` in the connection prompt; it is kept in the current browser tab's session storage. The API health endpoint is `http://localhost:8000/health` and interactive API docs are available at `/docs`.

For a local production-style run, build the frontend first; FastAPI then serves the static React bundle at the same origin as the API:

```bash
cd frontend && npm ci && npm run build
cd ..
uvicorn app.main:app --reload
```

Open `http://localhost:8000`. To use the old Streamlit fallback instead, start the API as above and run `API_BASE_URL=http://localhost:8000 streamlit run dashboard/app.py` in another terminal.

### Docker Compose

Set unique non-empty values for `API_AUTH_TOKEN`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and `N8N_ENCRYPTION_KEY` in `.env`. Docker builds the React bundle into the API image, so the dashboard and API share the same origin; the container uses PostgreSQL. Local non-container usage defaults to SQLite.

```bash
docker compose up --build
```

Dashboard and API: `http://localhost:8000` (API documentation at `/docs`). To start n8n too, run `docker compose --profile automation up --build`. Do not expose PostgreSQL or the n8n editor to the public internet without a deliberate network and authentication setup.

## Environment configuration

| Variable | Purpose | Default |
|---|---|---|
| `API_AUTH_TOKEN` | Bearer token for all protected API operations. Required. | unset; protected endpoints return 503 |
| `DATABASE_URL` | SQLAlchemy connection string. | local SQLite |
| `MAX_UPLOAD_MB` | Supplier upload size cap. | `10` |
| `SUPPLIER_FRESHNESS_HOURS` | Age after which a feed is flagged stale and cannot create inventory approvals. | `48` |
| `DEFAULT_SAFETY_STOCK` | Buffer applied to suppliers unless configured otherwise. | `0` |
| `DRY_RUN` | Global block on live Shopify writes. | `true` |
| `ALLOW_PRICE_UPDATES` | Additional explicit opt-in for Shopify selling-price changes. | `false` |
| `SHOPIFY_SHOP_DOMAIN`, `SHOPIFY_ADMIN_TOKEN` | Optional Shopify store domain and Admin API access token. | unset |
| `SHOPIFY_API_VERSION` | Shopify GraphQL Admin API version. | `2026-10` |
| `SHOPIFY_LOCATION_ID` | Optional inventory location GraphQL ID to use. | unset |
| `EMAIL_FROM`, `EMAIL_TO` | n8n daily email fields; SMTP credential is configured inside n8n. | unset |
| `POSTGRES_*`, `N8N_ENCRYPTION_KEY` | Docker Compose PostgreSQL and optional n8n settings. | set in `.env` |

## Run the sample workflow

The included business and products are fictional. In a local terminal, with dependencies installed and `.env` available:

```bash
python scripts/seed_demo.py
```

This creates the sample supplier and a mock/local Shopify inventory snapshot in the configured database. It does not connect to Shopify. Start the API, then list suppliers:

```bash
export API_AUTH_TOKEN='the-value-from-your-.env'
curl -H "Authorization: Bearer $API_AUTH_TOKEN" http://localhost:8000/api/suppliers
```

Use the returned supplier ID (for a fresh local database, usually `1`) to import the fictional feed and reconcile:

```bash
curl -X POST -H "Authorization: Bearer $API_AUTH_TOKEN" \
  -F "file=@sample_data/supplier_inventory.csv" \
  http://localhost:8000/api/suppliers/1/import

curl -X POST -H "Authorization: Bearer $API_AUTH_TOKEN" \
  http://localhost:8000/api/suppliers/1/reconcile
```

The sample feed includes these rows:

| SKU | Supplier stock | Reserved | Supplier cost |
|---|---:|---:|---:|
| CHAIR-001 | 25 | 2 | $45.00 |
| TABLE-002 | 0 | 0 | $120.00 |
| LAMP-003 | 15 | 1 | $18.50 |

The fictional Shopify snapshot has stocks 20, 4 and 10. With a one-unit supplier safety buffer, calculated supplier availability is 22, 0 and 13. Expect stock-increase proposals for the chair and lamp, a reduction proposal for the table, and an unknown Shopify SKU exception for `NEW-999`. These proposals are pending approvals; reconciliation itself does not update Shopify. `sample_data/expected_results.csv` contains the expected comparison.

In the dashboard, choose **Suppliers**, import the feed and run reconciliation. Review **Exceptions** and **Approvals**. Approve or reject proposed changes and use the preview button first. Live Shopify updates remain blocked while `DRY_RUN=true` or until valid Shopify credentials are configured.

## How stock and price changes are handled

A supplier stock change is recorded separately from the available supplier-vs-Shopify discrepancy. Effective availability is clamped to zero after supplier reservations and buffers. If the latest feed is stale or contains invalid/duplicate rows, the system creates warnings and does **not** create new inventory approvals. A missing supplier row is never treated as zero stock automatically.

A supplier cost movement is compared with the previous accepted feed using supplier-specific thresholds (default 10%). It produces a review exception. It never overwrites Shopify selling price. A retail price change is an explicit operator-entered request, and requires `ALLOW_PRICE_UPDATES=true`, an approval decision, `DRY_RUN=false`, a live request flag and Shopify credentials.

Duplicate supplier SKUs are invalidated for that import and recorded as exceptions. Unknown supplier SKUs require an explicit alias or manual mapping in the dashboard. A Shopify SKU absent from a supplier’s most recently mapped catalog is flagged as missing; mappings scope each supplier to its own products and persist so omitted products remain detectable.

For paid/unfulfilled orders, the Shopify adapter reads order number, statuses, line-item SKU and quantity. The engine uses explicit aliases and supplier availability, filters by supplier-owned mappings, and allocates available units across the orders in a reconciliation pass. Any shortage becomes a critical exception. The system will not cancel, refund, edit or fulfill orders.

## Shopify integration status and setup

Implemented adapter methods cover product/variant/inventory snapshot reads, eligible paid/unfulfilled order reads, inventory quantity writes with `inventorySetQuantities`, and separately gated variant selling-price writes. The API uses the Shopify Admin GraphQL API and the `X-Shopify-Access-Token` header. Shopify calls in automated tests are mocked. **No real Shopify account has been connected or tested.**

Read [Shopify setup and safety details](docs/shopify_setup.md) before configuring credentials. Inventory reads require Shopify product/inventory access scopes; inventory writes require `write_inventory`; order checks require order access. Actual app scopes, user permissions and store API behavior must be verified for the merchant’s app. Rate limiting follows Shopify GraphQL calculated-cost rules and requests use bounded retries. Shopify’s `inventorySetQuantities` documentation recommends compare-and-swap and, in API versions from 2026-04, requires `changeFromQuantity` and an idempotency key. See [Shopify authentication](https://shopify.dev/docs/api/usage/authentication), [inventorySetQuantities](https://shopify.dev/docs/api/admin-graphql/latest/mutations/inventorySetQuantities), [rate limits](https://shopify.dev/docs/api/usage/limits) and [versioning](https://shopify.dev/docs/api/usage/versioning).

## n8n workflows

Importable files are `n8n/supplier_data_import.json`, `shopify_reconciliation.json`, `approval_inventory_update.json`, `paid_order_check.json` and `daily_summary.json`. They use an authenticated FastAPI bearer token, and the file-upload webhook requires a Header Auth credential in n8n. The daily email node requires an SMTP credential selected after import. See [n8n setup and payload details](docs/n8n_setup.md).

The JSON exports have been generated locally; they have not been imported into a live n8n instance or tested with actual credentials. Manual/schedule triggers, API base URLs and webhook payload formats are documented. The approval workflow defaults to dry-run. Do not change it to live until the policy controls and credentials have been reviewed.

## Reports and example exceptions

Download product comparison files from the dashboard or authenticated endpoints:

```bash
curl -H "Authorization: Bearer $API_AUTH_TOKEN" -o products.csv \
  http://localhost:8000/api/reports/products.csv
curl -H "Authorization: Bearer $API_AUTH_TOKEN" -o products.xlsx \
  http://localhost:8000/api/reports/products.xlsx
```

Example findings include:

```text
supplier_stock_reduction | high | TABLE-002 | Effective supplier availability is 0, below Shopify available stock 4.
supplier_stock_increase | low  | CHAIR-001 | Effective supplier availability is 22, above Shopify available stock 20.
unknown_shopify_sku      | medium | NEW-999 | Supplier SKU has no exact Shopify variant match.
paid_order_stock_shortage| critical | CHAIR-001 | Paid order #1001 needs 3; only 2 supplier units are available.
```

Each finding includes a recommended operator action. Downloaded product reports compare supplier stock/cost with Shopify stock/selling price; they do not equate the two price fields.

## Security considerations

Keep `.env`, supplier files, database files and n8n execution data private. `.gitignore` excludes secrets and local data; `.dockerignore` excludes secrets from container build context. Only `.env.example` is intended for Git. The API limits uploads and validates extensions and fields. Shopify tokens are environment-only, and the adapter does not include them in logs.

The MVP uses a single shared bearer token for API operations and does not provide user identity, roles, CSRF management, OAuth, secret rotation or a production ingress layer. Use only on localhost or a protected network. Before commercial deployment, add proper user authentication/RBAC, TLS, managed secrets, database migrations/backups, upload quarantine/scanning, operational alerts, retention policies, concurrency controls for approvals, and a reviewed threat model.

## Limitations

- CSV/XLSX are the only implemented and tested supplier input formats. PDF, supplier REST APIs and supplier portal automation are explicit extension points, not functional adapters.
- Shopify methods use mocked tests only; real scopes, pagination characteristics and network behavior are not validated against a merchant store.
- Product/order sub-connections are bounded by Shopify query page sizes; large stores and unusually complex orders need load testing and potentially nested pagination/bulk operations.
- n8n JSON exports are not validated by importing/executing an n8n server. Credentials and environment variables must be set after import.
- The API sends no email or Telegram notifications. The daily n8n email flow is configurable; Telegram is not implemented.
- Price-change thresholds are configured per supplier, but there is no currency conversion or automated margin/repricing policy.
- SQLite/PostgreSQL schema creation uses SQLAlchemy `create_all`; migration tooling and multi-tenant isolation are not included.
- Passing unit and local integration tests does not establish production readiness.

## Future improvements

Add Alembic migrations, a per-user role model and authentication, configurable supplier-specific import schemas and currencies/FX rules, supplier REST adapters, tested PDF extraction and permitted portal adapters, robust nested Shopify pagination, webhook-based Shopify freshness, reservation reconciliation across multiple suppliers, alerts with email/Telegram providers, webhook signature/idempotency hardening, and load-tested production deployment/monitoring.

## Troubleshooting

- **Protected API routes return 503:** set `API_AUTH_TOKEN` in `.env` and restart the API. The token must match the dashboard and n8n bearer token.
- **401 from the API:** use `Authorization: Bearer <token>` and confirm the dashboard/n8n token matches the API.
- **No approval requests:** verify the SKU mapping is exact, the latest file has zero errors, the feed is within the freshness window, and Shopify snapshot includes variant, inventory item and location IDs. A reduction/increase must actually differ from current Shopify available stock.
- **Shopify sync returns 503:** credentials are not configured. The local demo snapshot can be used without Shopify.
- **Shopify request returns permission or GraphQL errors:** verify API version, app scopes, merchant user inventory permissions, shop domain and location ID. The adapter logs errors without tokens.
- **Stale quantity error:** Shopify stock changed after the approval was created. Sync again, reconcile and review the new expected value; do not remove compare-and-swap protection.
- **Excel file rejected:** use `.xlsx` with a header row. Required columns are SKU, stock/quantity and supplier cost; reserved stock, safety buffer, product name and currency are optional.
- **Compose refuses to start:** set non-empty `POSTGRES_USER`, `POSTGRES_PASSWORD` and `N8N_ENCRYPTION_KEY` in `.env`; also replace the API token placeholder.
- **n8n email fails:** attach an SMTP credential to the Email node and set the `EMAIL_FROM` and `EMAIL_TO` runtime variables.

## License

Released under the MIT License. See [LICENSE](LICENSE).
