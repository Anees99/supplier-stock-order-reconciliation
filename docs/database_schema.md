# Database schema

SQLAlchemy models are initialized with `Base.metadata.create_all()` at API startup. SQLite is the default local database. Docker Compose uses PostgreSQL 16. This MVP has no Alembic migration history; for an existing production database, add and review migrations before changing model schemas.

| Table | Purpose |
|---|---|
| `suppliers` | Supplier currency, reserved quantities, default safety buffer and explicit alias JSON. |
| `supplier_files` | File name, SHA-256 idempotency hash, import time, row counts and parse status. Original uploads are not retained by the API. |
| `supplier_products` | Latest valid normalized supplier row, prior stock/cost, optional row-specific safety override and source-row values. |
| `supplier_sku_mappings` | Exact, alias or manually reviewed supplier SKU to canonical Shopify SKU mapping. |
| `shopify_variants` | Shopify product/variant/inventory item/location IDs, exact SKU, available stock and selling price snapshot. |
| `reconciliation_runs` | Supplier run timestamps, status and summary counts. |
| `exceptions` | Actionable row or run findings, severity, status and recommended operator action. |
| `approval_requests` | Proposed inventory or explicit selling-price update, prior/proposed values and idempotency key. |
| `shopify_update_logs` | Dry-run/success/failure/blocked operation summaries without request credentials. |
| `orders` | Order name, payment/fulfillment status and line items limited to SKU/quantity; no buyer PII. |
| `audit_logs` | Actor, action, entity and JSON details for imports, mappings, decisions and run events. |

The shared-token MVP does not provide per-user identity. `decided_by` is an operator-supplied label for traceability, not a verified identity claim.
