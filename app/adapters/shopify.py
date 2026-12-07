import asyncio, hashlib, json, random, time
from typing import Any
import httpx
from app.config import get_settings

class ShopifyError(RuntimeError): pass

class ShopifyAdmin:
    def __init__(self, shop_domain=None, token=None, api_version=None, client=None):
        cfg = get_settings()
        self.shop = (shop_domain or cfg.shopify_shop_domain).strip().removeprefix("https://").rstrip("/")
        self.token = token or cfg.shopify_admin_token
        self.version = api_version or cfg.shopify_api_version
        self._client = client
        if not self.shop or not self.token: raise ShopifyError("Shopify credentials are not configured")

    @property
    def endpoint(self): return f"https://{self.shop}/admin/api/{self.version}/graphql.json"

    def _post(self, query, variables=None, retries=3):
        client = self._client or httpx.Client(timeout=30)
        headers = {"X-Shopify-Access-Token": self.token, "Content-Type": "application/json"}
        for attempt in range(retries + 1):
            try:
                response = client.post(self.endpoint, json={"query": query, "variables": variables or {}}, headers=headers)
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt >= retries: response.raise_for_status()
                    wait = float(response.headers.get("Retry-After", min(2 ** attempt, 8)))
                    time.sleep(wait + random.random() * .1)
                    continue
                response.raise_for_status()
                payload = response.json()
                if payload.get("errors"):
                    messages = "; ".join(e.get("message", "GraphQL error") for e in payload["errors"])
                    if "THROTTLED" in messages.upper() and attempt < retries:
                        time.sleep(min(2 ** attempt, 8)); continue
                    raise ShopifyError(messages)
                if not payload.get("data"): raise ShopifyError("Shopify returned no GraphQL data")
                return payload["data"]
            except httpx.HTTPError as exc:
                if attempt >= retries: raise ShopifyError(f"Shopify request failed: {exc}") from exc
                time.sleep(min(2 ** attempt, 8))
        raise ShopifyError("Shopify request retries exhausted")

    def list_variants(self, location_id: str | None = None, page_size=100):
        query = '''query Products($after: String) {
          products(first: 50, after: $after) { pageInfo { hasNextPage endCursor } edges { node { id title variants(first: 100) { edges { node { id title sku price inventoryItem { id inventoryLevels(first: 100) { edges { node { location { id } quantities(names: ["available"]) { name quantity } } } } } } } } } } }'''
        results, cursor, has_next = [], None, True
        while has_next:
            data = self._post(query, {"after": cursor})["products"]
            for product_edge in data["edges"]:
                product = product_edge["node"]
                for edge in product["variants"]["edges"]:
                    v = edge["node"]
                    levels = [x["node"] for x in v["inventoryItem"]["inventoryLevels"]["edges"]]
                    if location_id: levels = [x for x in levels if x["location"]["id"] == location_id]
                    for level in levels:
                        quantities = {q["name"]: q["quantity"] for q in level.get("quantities", [])}
                        results.append({"product_gid": product["id"], "variant_gid": v["id"], "inventory_item_gid": v["inventoryItem"]["id"],
                          "location_gid": level["location"]["id"], "sku": v.get("sku") or "", "title": f'{product["title"]} - {v.get("title", "")}',
                          "available": int(quantities.get("available", 0)), "price": v.get("price")})
            has_next = data["pageInfo"]["hasNextPage"]
            cursor = data["pageInfo"]["endCursor"]
        return results

    def list_unfulfilled_paid_orders(self, page_size=100):
        query = '''query Orders($after: String) { orders(first: 100, after: $after, query: "status:open financial_status:paid fulfillment_status:unfulfilled") { pageInfo { hasNextPage endCursor } edges { node { id name displayFinancialStatus displayFulfillmentStatus lineItems(first: 100) { edges { node { sku quantity } } } } } } }'''
        result, cursor, has_next = [], None, True
        while has_next:
            data = self._post(query, {"after": cursor})["orders"]
            for edge in data["edges"]:
                order = edge["node"]
                result.append({"id": order["id"], "name": order["name"], "financial_status": str(order["displayFinancialStatus"]).lower(),
                    "fulfillment_status": str(order["displayFulfillmentStatus"]).lower(),
                    "line_items": [{"sku": li["node"].get("sku") or "", "quantity": int(li["node"]["quantity"])} for li in order["lineItems"]["edges"]]})
            has_next = data["pageInfo"]["hasNextPage"]
            cursor = data["pageInfo"]["endCursor"]
        return result

    def set_inventory(self, inventory_item_gid: str, location_gid: str, quantity: int,
                      expected_quantity: int, idempotency_key: str, reason="correction"):
        if quantity < 0: raise ValueError("Inventory quantity cannot be negative")
        mutation = '''mutation SetInventory($input: InventorySetQuantitiesInput!, $key: String!) @idempotent(key: $key) {
          inventorySetQuantities(input: $input) { inventoryAdjustmentGroup { createdAt reason changes { name delta quantityAfterChange } } userErrors { field code message } }
        }'''
        variables = {"key": idempotency_key, "input": {"name": "available", "reason": reason,
          "referenceDocumentUri": f"supplier-reconciliation://approval/{idempotency_key}",
          "quantities": [{"inventoryItemId": inventory_item_gid, "locationId": location_gid,
            "quantity": int(quantity), "changeFromQuantity": int(expected_quantity)}]}}
        data = self._post(mutation, variables)["inventorySetQuantities"]
        errors = data.get("userErrors") or []
        if errors: raise ShopifyError("; ".join(e.get("message", "Inventory mutation failed") for e in errors))
        return data.get("inventoryAdjustmentGroup")

    def set_variant_price(self, product_gid: str, variant_gid: str, price: str):
        mutation = '''mutation UpdatePrice($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
          productVariantsBulkUpdate(productId: $productId, variants: $variants) { productVariants { id price } userErrors { field message } }
        }'''
        data = self._post(mutation, {"productId": product_gid, "variants": [{"id": variant_gid, "price": str(price)}]})["productVariantsBulkUpdate"]
        if data.get("userErrors"): raise ShopifyError("; ".join(e.get("message", "Price update failed") for e in data["userErrors"]))
        return data.get("productVariants", [])
