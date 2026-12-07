# n8n setup

The files under `n8n/` are n8n JSON exports. Import each through **Workflows → Import from File**. The JSONs do not contain Shopify credentials, API tokens or SMTP passwords.

## Shared configuration

Set `API_BASE_URL` and `API_AUTH_TOKEN` in the n8n runtime environment. The Compose profile `automation` supplies them from `.env` and exposes the API to n8n as `http://api:8000`. These workflows use environment expressions; Compose sets `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`. Protect n8n access, its encryption key and execution logs. Do not publish its editor port openly without authentication/TLS.

The API token must exactly match FastAPI's `API_AUTH_TOKEN`. In a standalone n8n deployment, either allow expressions for the named runtime variables or replace each Authorization header expression with an n8n Header Auth credential. Never paste a real bearer token into a checked-in workflow export.

## Workflow exports

| File | Trigger and operation | Required setup |
|---|---|---|
| `supplier_data_import.json` | Webhook `POST /webhook/supplier-stock-import` receives a multipart binary property named `data` plus JSON `supplier_id`, imports the file, then reconciles that supplier. | API URL/token; create/select an n8n Header Auth credential on the webhook; CSV/XLSX field name `file` is passed to FastAPI. |
| `shopify_reconciliation.json` | Manual or every 6 hours; syncs Shopify product/inventory snapshot, then reconciles each configured supplier. | API URL/token and Shopify Admin API credentials/scopes configured in FastAPI. |
| `approval_inventory_update.json` | Manual or every 15 minutes; asks FastAPI to process approved updates in dry-run mode. | API URL/token. To enable live execution, deliberately change the node query to `dry_run=false`, set `DRY_RUN=false`, and verify Shopify credentials and approvals. |
| `paid_order_check.json` | Manual or every 2 hours; refreshes Shopify inventory and runs reconciliation, which fetches eligible paid/unfulfilled orders and records stock risks. | API URL/token and Shopify `read_orders` plus inventory access. |
| `daily_summary.json` | Manual or daily at 08:00; calls the overview summary and sends an email. | API URL/token, `EMAIL_FROM`, `EMAIL_TO`, plus an SMTP credential selected on the Email node after import. |

Workflow JSON syntax has been generated locally, but the workflows have not been imported into or executed against a live n8n instance. Test them in a development n8n first. The upload webhook uses Header Auth and must have a credential attached after import. The email node similarly requires selecting an SMTP credential. Webhook payload and binary property names are described above. Schedule trigger timezone follows the n8n instance timezone.

## API payload for file webhook

Send `multipart/form-data` with binary field `data` containing the supplier file and a JSON/form value `supplier_id`. The workflow passes the file as the API multipart field `file`. The API validates file extension and upload size. Do not forward private supplier data into public webhook logs; secure the webhook URL and configure n8n execution-data retention.
