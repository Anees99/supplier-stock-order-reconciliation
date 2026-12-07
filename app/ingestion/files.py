import csv, io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from openpyxl import load_workbook

@dataclass
class ParsedRow:
    row_number: int
    sku: str
    name: str
    stock: int | None
    reserved: int
    safety_stock_override: int | None
    cost: Decimal | None
    currency: str
    raw: dict[str, Any]
    errors: list[str]

ALIASES = {
    "sku": {"sku", "supplier_sku", "item_code", "product_sku"},
    "name": {"name", "product", "product_name", "description"},
    "stock": {"stock", "quantity", "supplier_stock", "available", "qty"},
    "reserved": {"reserved", "reserved_stock", "allocated"},
    "safety_stock": {"safety_stock", "safety_stock_override", "safety_buffer", "buffer"},
    "cost": {"cost", "supplier_cost", "unit_cost", "price", "supplier_price"},
    "currency": {"currency", "currency_code"},
}

def _key(v): return str(v or "").strip().lower().replace(" ", "_").replace("-", "_")
def _normalize_row(row, number):
    mapped = {}
    for key, value in row.items():
        normalized = _key(key)
        for field, choices in ALIASES.items():
            if normalized in choices and field not in mapped: mapped[field] = value
    errors, sku = [], str(mapped.get("sku") or "").strip()
    if not sku: errors.append("missing SKU")
    stock = None
    raw_stock = mapped.get("stock")
    try:
        if raw_stock is None or str(raw_stock).strip() == "": errors.append("missing stock"); stock = None
        else:
            d = Decimal(str(raw_stock).strip())
            if d != d.to_integral_value(): errors.append("stock must be a whole number")
            elif d < 0: errors.append("stock cannot be negative")
            else: stock = int(d)
    except (InvalidOperation, ValueError): errors.append("invalid stock quantity")
    reserved = 0
    try:
        raw_reserved = mapped.get("reserved")
        if raw_reserved not in (None, ""):
            d = Decimal(str(raw_reserved))
            if d < 0 or d != d.to_integral_value(): errors.append("reserved stock must be a non-negative whole number")
            else: reserved = int(d)
    except (InvalidOperation, ValueError): errors.append("invalid reserved stock")
    safety_stock = None
    try:
        raw_safety = mapped.get("safety_stock")
        if raw_safety not in (None, ""):
            d = Decimal(str(raw_safety))
            if d < 0 or d != d.to_integral_value(): errors.append("safety stock must be a non-negative whole number")
            else: safety_stock = int(d)
    except (InvalidOperation, ValueError): errors.append("invalid safety stock")
    cost = None
    raw_cost = mapped.get("cost")
    try:
        if raw_cost not in (None, ""):
            cost = Decimal(str(raw_cost).strip().replace(",", ""))
            if not cost.is_finite() or cost < 0: errors.append("cost must be a finite non-negative amount"); cost = None
    except (InvalidOperation, ValueError): errors.append("invalid cost")
    if mapped.get("cost") in (None, ""): errors.append("missing supplier cost")
    return ParsedRow(number, sku, str(mapped.get("name") or "").strip(), stock, reserved, safety_stock, cost,
                     str(mapped.get("currency") or "USD").strip().upper(), row, errors)

def parse_supplier_file(filename: str, content: bytes) -> list[ParsedRow]:
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".csv":
            text = content.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            if not reader.fieldnames: raise ValueError("CSV must include a header row")
            rows = [_normalize_row(r, i) for i, r in enumerate(reader, 2)]
        elif suffix in {".xlsx", ".xlsm"}:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            ws = wb.active
            values = ws.iter_rows(values_only=True)
            headers = next(values, None)
            if not headers: raise ValueError("Excel workbook must contain a header row")
            keys = [str(h or "") for h in headers]
            rows = [_normalize_row(dict(zip(keys, values_row)), i) for i, values_row in enumerate(values, 2)]
            wb.close()
        else: raise ValueError("Supported file types are .csv and .xlsx")
    except (UnicodeDecodeError, csv.Error, OSError) as exc:
        raise ValueError(f"Could not parse supplier file: {exc}") from exc
    return rows

def duplicate_skus(rows: list[ParsedRow]) -> set[str]:
    seen, duplicates = set(), set()
    for row in rows:
        if row.sku:
            if row.sku in seen: duplicates.add(row.sku)
            seen.add(row.sku)
    return duplicates
