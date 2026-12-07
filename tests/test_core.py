from pathlib import Path
from types import SimpleNamespace
import httpx
import pytest
import json
from openpyxl import Workbook
from app.ingestion.files import parse_supplier_file, duplicate_skus
from app.reconciliation.engine import reconcile, check_paid_orders
from app.approvals.policy import is_live_write_allowed, update_idempotency_key
from app.adapters.shopify import ShopifyAdmin, ShopifyError

SAMPLE = Path(__file__).parents[1] / "sample_data" / "supplier_inventory.csv"
def variants():
    return [
      {"sku":"CHAIR-001", "available":20, "price":89.0, "variant_gid":"gid://shopify/ProductVariant/1"},
      {"sku":"TABLE-002", "available":4, "price":249.0},
      {"sku":"LAMP-003", "available":10, "price":39.0},
    ]

def test_csv_parsing():
    rows = parse_supplier_file("inventory.csv", SAMPLE.read_bytes())
    assert len(rows) == 4 and rows[0].sku == "CHAIR-001" and rows[0].stock == 25
    assert str(rows[0].cost) == "45.00"

def test_excel_parsing():
    wb = Workbook(); ws = wb.active
    ws.append(["SKU", "Supplier Stock", "Supplier Cost"]); ws.append(["X-1", 7, 3.25])
    import io
    buf = io.BytesIO(); wb.save(buf)
    rows = parse_supplier_file("stock.xlsx", buf.getvalue())
    assert rows[0].sku == "X-1" and rows[0].stock == 7

def test_invalid_file_and_row():
    with pytest.raises(ValueError): parse_supplier_file("file.pdf", b"pdf")
    rows = parse_supplier_file("bad.csv", b"SKU,Stock,Cost\nX,1.5,-2\n")
    assert "stock must be a whole number" in rows[0].errors
    assert "cost must be a finite non-negative amount" in rows[0].errors

def test_duplicate_skus_are_reported():
    rows = parse_supplier_file("dupes.csv", b"SKU,Stock,Cost\nA,3,2\nA,4,2\n")
    assert duplicate_skus(rows) == {"A"}
    assert len([f for f in reconcile(rows, []) if f.type == "duplicate_sku"]) == 1

def test_exact_sku_only_and_unknown():
    rows = parse_supplier_file("feed.csv", b"SKU,Stock,Cost,Name\nCHAIR-001,5,2,Chair\nCHAIR-00I,5,2,Chair\n")
    findings = reconcile(rows, variants())
    assert any(f.type == "unknown_shopify_sku" and f.sku == "CHAIR-00I" for f in findings)
    assert not any(f.sku == "CHAIR-00I" and f.type.startswith("supplier_stock") for f in findings)

def test_explicit_alias_mapping():
    rows = parse_supplier_file("feed.csv", b"SKU,Stock,Cost\nCHAIR-VENDOR,25,10\n")
    findings = reconcile(rows, variants(), aliases={"CHAIR-VENDOR":"CHAIR-001"})
    assert any(f.type == "supplier_stock_increase" and f.sku == "CHAIR-001" for f in findings)
    assert not any(f.type == "unknown_shopify_sku" for f in findings)

def test_stock_delta_and_safety_stock():
    rows = parse_supplier_file("feed.csv", b"SKU,Stock,Reserved Stock,Cost\nA,10,2,1\nB,1,0,1\n")
    vs = [{"sku":"A","available":9},{"sku":"B","available":4}]
    findings = reconcile(rows, vs, safety_stock=1)
    a = [f for f in findings if f.sku == "A" and f.type == "supplier_stock_reduction"][0]
    b = [f for f in findings if f.sku == "B" and f.type == "supplier_stock_reduction"][0]
    assert a.proposed_value == "7" and b.proposed_value == "0"

def test_missing_supplier_and_duplicate_shopify_sku():
    rows = parse_supplier_file("feed.csv", b"SKU,Stock,Cost\nA,4,1\n")
    findings = reconcile(rows, [{"sku":"A","available":4},{"sku":"A","available":4},{"sku":"MISSING","available":2}])
    assert {f.type for f in findings} >= {"duplicate_shopify_sku", "missing_supplier_product"}

def test_supplier_cost_change_is_separate_from_selling_price():
    row = SimpleNamespace(supplier_sku="A", canonical_sku="A", stock=5, reserved=0, cost=13.0, previous_cost=10.0, errors=[])
    findings = reconcile([row], [{"sku":"A","available":5,"price":99.0}])
    price = [f for f in findings if f.type == "supplier_price_increase"][0]
    assert price.previous_value == "10.0" and price.proposed_value == "13.0"
    assert "selling price was not changed" in price.description

def test_paid_order_insufficient_stock_only_flags_unfulfilled_paid():
    orders = [{"name":"#1001","financial_status":"paid","fulfillment_status":"unfulfilled","line_items":[{"sku":"A","quantity":3}]},
              {"name":"#1002","financial_status":"pending","line_items":[{"sku":"A","quantity":9}]}]
    found = check_paid_orders(orders, {"A":2})
    assert len(found) == 1 and found[0].type == "paid_order_stock_shortage"
    assert "Never auto-cancel" in found[0].recommended_action

def test_approval_policy_and_idempotency_key():
    assert is_live_write_allowed("approved", False, False)
    assert not is_live_write_allowed("pending", False, False)
    assert not is_live_write_allowed("approved", True, False)
    assert not is_live_write_allowed("approved", False, True)
    a = update_idempotency_key(1,"v","l",4,"abc")
    assert a == update_idempotency_key(1,"v","l",4,"abc") and a != update_idempotency_key(1,"v","l",5,"abc")

def test_shopify_inventory_mutation_uses_cas_idempotency_and_no_secret_logs():
    captured = {}
    def handler(request):
        captured.update(json.loads(request.content))
        assert request.headers.get("X-Shopify-Access-Token") == "secret-token"
        return httpx.Response(200, json={"data":{"inventorySetQuantities":{"inventoryAdjustmentGroup":{"reason":"test"},"userErrors":[]}}})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = ShopifyAdmin("sample.myshopify.com", "secret-token", "2026-10", client)
    result = adapter.set_inventory("item", "location", 3, 5, "abc-key")
    assert result["reason"] == "test"
    assert "@idempotent" in captured["query"]
    quantity = captured["variables"]["input"]["quantities"][0]
    assert quantity["quantity"] == 3 and quantity["changeFromQuantity"] == 5
    assert "secret-token" not in str(captured)

def test_shopify_api_user_errors_and_http_failures():
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"data":{"inventorySetQuantities":{"inventoryAdjustmentGroup":None,"userErrors":[{"message":"stale quantity"}]}}})))
    api = ShopifyAdmin("sample.myshopify.com", "x", "2026-10", client)
    with pytest.raises(ShopifyError, match="stale quantity"): api.set_inventory("i","l",2,3,"k")
    bad = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(500, text="server error")))
    api = ShopifyAdmin("sample.myshopify.com", "x", "2026-10", bad)
    with pytest.raises(ShopifyError): api._post("query { shop { name } }", retries=0)


def test_product_safety_buffer_overrides_supplier_default():
    rows = parse_supplier_file("feed.csv", b"SKU,Stock,Cost,Safety Buffer\nA,10,1,4\nB,10,1,\n")
    findings = reconcile(rows, [{"sku":"A","available":7},{"sku":"B","available":7}], safety_stock=1)
    changes = {f.sku: f for f in findings if f.type == "supplier_stock_reduction"}
    assert changes["A"].proposed_value == "6"  # row override: 10 - 4
    increases = {f.sku: f for f in findings if f.type == "supplier_stock_increase"}
    assert increases["B"].proposed_value == "9"  # supplier fallback: 10 - 1

def test_paid_order_checks_accumulate_and_respect_supplier_scope():
    orders = [
      {"name":"#1","financial_status":"paid","fulfillment_status":"unfulfilled","line_items":[{"sku":"A","quantity":2}]},
      {"name":"#2","financial_status":"paid","fulfillment_status":"unfulfilled","line_items":[{"sku":"A","quantity":2}]},
      {"name":"#3","financial_status":"paid","fulfillment_status":"unfulfilled","line_items":[{"sku":"B","quantity":9}]},
    ]
    findings = check_paid_orders(orders, {"A":3,"B":0}, eligible_skus={"A"})
    assert len(findings) == 1 and "#2" in findings[0].description

def test_supplier_feed_stock_delta_is_reported_even_if_shopify_matches():
    row = SimpleNamespace(supplier_sku="A", canonical_sku="A", stock=6, previous_stock=10, reserved=0,
                          safety_stock_override=0, cost=5.0, previous_cost=5.0, errors=[])
    findings = reconcile([row], [{"sku":"A", "available":6}])
    delta = [f for f in findings if f.type == "supplier_feed_stock_reduction"]
    assert len(delta) == 1 and delta[0].previous_value == "10" and delta[0].proposed_value == "6"
