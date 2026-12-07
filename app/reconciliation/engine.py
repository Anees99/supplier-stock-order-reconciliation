from dataclasses import dataclass
from typing import Any

@dataclass
class Finding:
    type: str
    severity: str
    sku: str
    description: str
    recommended_action: str
    previous_value: str = ""
    proposed_value: str = ""

def _get(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)

def reconcile(supplier_rows, shopify_variants, aliases=None, safety_stock=0, reserved_stock=0,
              price_increase_threshold=0.10, price_decrease_threshold=0.10):
    """Compare the latest valid supplier rows to exact Shopify SKUs.

    Names are deliberately never used to infer SKU matches. Alias mappings must be explicit.
    """
    aliases = aliases or {}
    findings: list[Finding] = []
    suppliers_by_canonical: dict[str, list[Any]] = {}
    raw_skus = set()
    for row in supplier_rows:
        supplier_sku = _get(row, "sku") or _get(row, "supplier_sku") or ""
        supplier_sku = str(supplier_sku).strip()
        if not supplier_sku: continue
        if supplier_sku in raw_skus:
            findings.append(Finding("duplicate_sku", "high", supplier_sku, "Supplier file contains this SKU more than once.", "Resolve duplicate rows and re-import."))
            continue
        raw_skus.add(supplier_sku)
        row_errors = _get(row, "errors", []) or []
        if row_errors:
            findings.append(Finding("invalid_supplier_row", "high", supplier_sku, "; ".join(row_errors), "Correct the source row and re-import."))
            continue
        canonical = _get(row, "canonical_sku") or aliases.get(supplier_sku, supplier_sku)
        suppliers_by_canonical.setdefault(str(canonical), []).append(row)
    shopify_by_sku = {}
    for variant in shopify_variants:
        sku = _get(variant, "sku", "") or ""
        if sku: shopify_by_sku.setdefault(sku, []).append(variant)
    for sku, variants in shopify_by_sku.items():
        if len(variants) > 1:
            findings.append(Finding("duplicate_shopify_sku", "high", sku, "Multiple Shopify variants use the same SKU; exact mapping is ambiguous.", "Resolve duplicate Shopify variant SKUs before updating."))
    for sku, rows in suppliers_by_canonical.items():
        if len(rows) > 1:
            findings.append(Finding("ambiguous_supplier_mapping", "high", sku, "More than one supplier row maps to this Shopify SKU.", "Review the supplier SKU aliases manually."))
            continue
        row = rows[0]
        variants = shopify_by_sku.get(sku, [])
        if not variants:
            findings.append(Finding("unknown_shopify_sku", "medium", sku, "Supplier SKU has no exact Shopify variant match.", "Add an explicit SKU mapping or create the Shopify variant."))
            continue
        if len(variants) > 1: continue
        variant = variants[0]
        current = int(_get(variant, "available", 0) or 0)
        stock = _get(row, "stock")
        if stock is None: continue
        previous_stock = _get(row, "previous_stock")
        if previous_stock is not None and int(previous_stock) != int(stock):
            if int(stock) < int(previous_stock):
                findings.append(Finding("supplier_feed_stock_reduction", "high", sku, f"Supplier-reported stock fell from {previous_stock} to {stock} since the previous accepted feed.", "Review the change and open commitments; available stock calculations also apply reservations and safety buffers.", str(previous_stock), str(stock)))
            else:
                findings.append(Finding("supplier_feed_stock_increase", "low", sku, f"Supplier-reported stock rose from {previous_stock} to {stock} since the previous accepted feed.", "Confirm the supplier feed is current before relying on the additional stock.", str(previous_stock), str(stock)))
        row_safety = _get(row, "safety_stock_override")
        effective_safety = int(safety_stock) if row_safety is None else int(row_safety)
        available = max(0, int(stock) - int(_get(row, "reserved", 0) or 0) - int(reserved_stock) - effective_safety)
        if available < current:
            findings.append(Finding("supplier_stock_reduction", "high", sku, f"Effective supplier availability is {available}, below Shopify available stock {current}.", "Review open orders and approve a conservative inventory update.", str(current), str(available)))
        elif available > current:
            findings.append(Finding("supplier_stock_increase", "low", sku, f"Effective supplier availability is {available}, above Shopify available stock {current}.", "Approve an inventory increase if the feed is current.", str(current), str(available)))
        current_cost = _get(row, "cost")
        previous_cost = _get(row, "previous_cost")
        if current_cost is not None and previous_cost not in (None, "") and float(previous_cost) != 0:
            change = (float(current_cost) - float(previous_cost)) / abs(float(previous_cost))
            if change >= price_increase_threshold:
                findings.append(Finding("supplier_price_increase", "medium", sku, f"Supplier cost increased {change:.1%} since the previous accepted feed. Shopify selling price was not changed.", "Review margin and decide separately whether to change the selling price.", str(previous_cost), str(current_cost)))
            elif change <= -price_decrease_threshold:
                findings.append(Finding("supplier_price_decrease", "low", sku, f"Supplier cost decreased {-change:.1%} since the previous accepted feed. Shopify selling price was not changed.", "Review margin; cost and selling price remain separate values.", str(previous_cost), str(current_cost)))
    for sku in shopify_by_sku:
        if sku not in suppliers_by_canonical:
            findings.append(Finding("missing_supplier_product", "medium", sku, "Shopify SKU was not present in the latest valid supplier feed.", "Check feed completeness and supplier availability; do not set stock to zero automatically."))
    return findings

def check_paid_orders(orders, available_by_sku, aliases=None, reservations=None, eligible_skus=None):
    aliases, reservations = aliases or {}, reservations or {}
    eligible_skus = set(eligible_skus) if eligible_skus is not None else None
    remaining = {sku: max(0, int(qty) - int(reservations.get(sku, 0))) for sku, qty in available_by_sku.items()}
    results = []
    for order in orders:
        if str(order.get("financial_status", "")).lower() not in {"paid", "partially_paid"}: continue
        if str(order.get("fulfillment_status", "")).lower() in {"fulfilled", "closed"}: continue
        for item in order.get("line_items", []):
            sku = item.get("sku") or ""
            canonical = aliases.get(sku, sku)
            if eligible_skus is not None and canonical not in eligible_skus: continue
            qty = int(item.get("quantity", 0))
            avail = max(0, remaining.get(canonical, 0))
            if qty > avail:
                results.append(Finding("paid_order_stock_shortage", "critical", canonical,
                    f"Paid order {order.get('name', order.get('id', 'unknown'))} needs {qty}; only {avail} supplier units are available after reservations.",
                    "Contact the operator to source or communicate a delay. Never auto-cancel, refund or edit a paid order.", str(avail), str(qty)))
            remaining[canonical] = max(0, avail - qty)
    return results
