# Shopify setup

The adapter uses the Shopify Admin GraphQL API. The default version is `2026-10`, configurable with `SHOPIFY_API_VERSION`. Check Shopify's [API versioning policy](https://shopify.dev/docs/api/usage/versioning) before deployment and set a supported quarterly version deliberately.

Create a Shopify custom app and grant only the scopes required by the features you enable:

- `read_products` and `read_inventory` for product variants, SKU and inventory snapshots.
- `write_inventory` for inventory quantity updates.
- `read_orders` for paid/unfulfilled order checks. Access to older orders may require Shopify's protected customer data approval, although this MVP only requests order number, payment/fulfillment state, SKU and quantity.
- Price writes use product variant write permissions; set only the applicable write scope required by your Shopify app configuration.

Set `SHOPIFY_SHOP_DOMAIN`, `SHOPIFY_ADMIN_TOKEN`, and optionally `SHOPIFY_LOCATION_ID` in `.env`. Never commit this file. Shopify authenticates Admin API requests using the `X-Shopify-Access-Token` header; the token is never included in application logs.

The adapter paginates products and orders and retries throttled/server responses. Shopify GraphQL uses calculated query-cost throttling; inspect Shopify's [rate-limit guidance](https://shopify.dev/docs/api/usage/limits) when scaling. This MVP queries variants and inventory levels nested under product pages; review store-specific catalog sizes and access scopes before production use.

## Safe inventory writes

The inventory writer uses `inventorySetQuantities` with absolute values, `changeFromQuantity` compare-and-swap and Shopify's `@idempotent` directive. The default API version `2026-10` is after Shopify's 2026-04 change that requires `changeFromQuantity` and an idempotency key. A stale quantity returns a failure rather than silently overwriting a concurrent change.

Inventory updates require an approved `ApprovalRequest`, `DRY_RUN=false`, an explicit request with `dry_run=false`, and working Shopify credentials. Importing supplier data or running reconciliation never writes to Shopify. If the Shopify mutation succeeds, the approval becomes `applied`; if it fails, the operation is recorded and can be retried with the same idempotency key.

## Price updates

Supplier cost and Shopify selling price are stored and displayed separately. A supplier cost change creates a review exception; it does not calculate or overwrite the selling price. To change a selling price, explicitly enable `ALLOW_PRICE_UPDATES=true`, submit a proposed price through the dashboard or `POST /api/prices/propose`, review and approve it, disable global dry-run deliberately, and apply the approved change. Price updates are disabled by default.

## Local mocks and limitations

Automated tests use mocked HTTP responses and make no real Shopify requests. A developer store or real store integration has not been tested by this repository. Query schemas and permissions should be verified against the merchant's app configuration. This MVP does not cancel/refund orders and does not mutate order fulfillment.

## Sources

- [Shopify API authentication](https://shopify.dev/docs/api/usage/authentication)
- [Shopify `inventorySetQuantities`](https://shopify.dev/docs/api/admin-graphql/latest/mutations/inventorySetQuantities)
- [Shopify API limits](https://shopify.dev/docs/api/usage/limits)
