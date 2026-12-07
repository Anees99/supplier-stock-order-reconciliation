# Troubleshooting

## API and dashboard

- **Protected operations return 503:** set a long random `API_AUTH_TOKEN` in `.env`, then restart API and dashboard.
- **401 Unauthorized:** send `Authorization: Bearer <API_AUTH_TOKEN>`; make sure the dashboard and n8n values match.
- **Upload returns 415/413/422:** only CSV/XLSX are supported; check the upload cap, header names, required SKU/stock/cost values and numeric validation messages.
- **No update approvals were created:** the file may be stale, contain invalid/duplicate rows, or have no exact/mapped SKU. Check the feed freshness and open exceptions. Approval requests are generated only for stock differences with known Shopify inventory item and location IDs.
- **Product is missing from the supplier:** add an explicit supplier-to-Shopify mapping or import a clean feed containing that product. The system will not infer a match from names.
- **Dashboard cannot reach API:** verify the API is running and use `http://localhost:8000` from a local dashboard, or `http://api:8000` inside Compose.

## Shopify

- **403/GraphQL errors:** verify Admin API version, token, app access scopes and the merchant user’s inventory permissions. `write_inventory` is required for inventory mutation.
- **No inventory level appears:** check `SHOPIFY_LOCATION_ID`; the adapter snapshots variant levels for the selected location or all returned locations.
- **Throttle or 5xx:** the adapter applies bounded retries. If repeated, reduce request frequency and check Shopify GraphQL query-cost limits.
- **Stale compare-and-swap error:** inventory changed after approval. Sync, reconcile and ask an operator to review a new proposal. Never bypass `changeFromQuantity` merely to force an update.

## Docker and n8n

- **PostgreSQL is unhealthy:** verify `POSTGRES_USER`, `POSTGRES_PASSWORD` and database values; inspect `docker compose logs postgres`.
- **n8n expressions cannot read env variables:** Compose enables `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`. For standalone n8n, configure an appropriate secret/credential mechanism instead of embedding values in JSON.
- **Upload webhook returns unauthorized:** attach an n8n Header Auth credential to the webhook and send the configured header with multipart binary property `data` and a supplier ID.
- **Daily email fails:** attach an SMTP credential to the Email node; set `EMAIL_FROM` and `EMAIL_TO`.
- **Workflow import fails or nodes display warnings:** test with the n8n version you run. These exports have not been imported into a live n8n server; the export nodes may need version-specific adjustment.
