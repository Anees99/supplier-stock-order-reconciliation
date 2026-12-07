# Architecture

## Runtime components

- **FastAPI** owns the protected import, reconciliation, approval, report and Shopify-sync endpoints.
- **Python ingestion and reconciliation modules** normalize CSV/XLSX rows, enforce exact or explicitly mapped SKU matching, apply buffers, and produce findings.
- **SQLAlchemy** persists supplier configuration, feed metadata, product snapshots, SKU mappings, Shopify variants, orders, reconciliation runs, exceptions, approvals and audit/update logs.
- **Streamlit** is an operator console. It calls FastAPI and does not connect directly to the database.
- **Shopify GraphQL adapter** is an optional outbound integration. It is read-only unless an approved update is explicitly applied outside dry-run mode.
- **n8n** is an optional orchestrator. The exported JSON files are starter workflows; configure API URL/token and notification credentials after import.

## Safety invariants

1. Supplier SKU aliases are explicit. Similar product names are never used to infer a match.
2. Supplier cost never becomes Shopify selling price implicitly.
3. A stale or incomplete supplier feed cannot create inventory update approvals.
4. Supplier availability is stock minus supplier reservations and applicable safety buffers. Row-level safety buffer overrides supplier-level buffer.
5. Paid orders with shortages create critical exceptions only. They are not cancelled, refunded or modified.
6. Inventory updates require approval, application-level dry-run disabled, and a request-level live flag. Shopify compare-and-swap and idempotency protect retries and stale quantities.
7. API tokens and access tokens are not written to logs or sample data.

## MVP boundaries

CSV and XLSX ingestion, local SQLite, PostgreSQL via Docker Compose, reconciliation, dashboard review, mock-tested Shopify GraphQL helpers, and importable n8n workflow exports are present. PDF extraction, supplier REST APIs, supplier portal browser automation, automatic email from the API, Telegram notifications and production authentication/authorization beyond a shared bearer token are not implemented. Do not enable public network access without adding a proper identity provider, TLS termination, role-based authorization, secret management and operational monitoring.
