# Supplier integration guide

## Implemented file inputs

CSV (`.csv`) and Excel workbook (`.xlsx`; first worksheet, first row as header) are implemented. The upload API uses multipart field `file`, accepts files up to `MAX_UPLOAD_MB`, validates extension and parses these field aliases case-insensitively:

- SKU: `SKU`, `supplier_sku`, `item_code`, `product_sku` (required)
- Stock: `stock`, `quantity`, `supplier_stock`, `available`, `qty` (required; non-negative whole number)
- Cost: `cost`, `supplier_cost`, `unit_cost`, `price`, `supplier_price` (required; finite non-negative decimal)
- Reserved: `reserved`, `reserved_stock`, `allocated` (optional non-negative whole number)
- Safety buffer: `safety_stock`, `safety_stock_override`, `safety_buffer`, `buffer` (optional; overrides supplier buffer)
- Product name and currency are optional.

Unknown/missing fields produce row errors. Duplicate SKU rows are invalidated rather than choosing an arbitrary row. Invalid and duplicate rows are recorded as exceptions. A feed containing row errors cannot create inventory approvals. The API stores normalized source-row data and a SHA-256 file hash, not a copy of the uploaded file.

## Exact SKU mapping

The default is an exact string match. Use the Suppliers dashboard's **Add or correct an explicit SKU mapping** panel when a supplier calls an item `VEND-123` but Shopify uses `CHAIR-001`. The mapping is persisted and audited. No fuzzy-name matching is performed. A supplier may be associated with multiple Shopify SKUs; duplicate supplier or Shopify SKUs require operator resolution.

## Stock buffers and cost-change thresholds

Set supplier-level safety and reserved-stock values when creating the supplier. A feed row may specify a per-product safety buffer. Effective available stock is clamped at zero after these deductions. Supplier cost change thresholds default to 10% increase/decrease and can be supplied in the API form when creating a supplier; valid ratios are 0–10 (for example, `0.10` means 10%). Changing those thresholds through a dedicated edit endpoint is not implemented yet.

A supplier cost increase/decrease is compared with the prior accepted valid row for that supplier SKU. It creates an exception and never changes Shopify selling price. A proposed Shopify selling price is entered explicitly through the Products page/API only when `ALLOW_PRICE_UPDATES=true`, then must be approved.

## Planned adapters

PDF, generic supplier REST API and supplier portal automation are not implemented. `app/adapters/future_sources.py` contains explicit not-implemented extension points; do not rely on them. Add a tested supplier-specific adapter that documents authentication, pagination, rate limits, terms of use and data validation before enabling an additional source.
