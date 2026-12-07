from pathlib import Path
import csv
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.database import init_db, SessionLocal
from app.models import Supplier, SupplierProduct, ShopifyVariant
from app.ingestion.files import parse_supplier_file

def main():
    init_db(); db = SessionLocal()
    try:
        supplier = db.query(Supplier).filter_by(name="Northstar Furnishings (Sample)").first()
        if not supplier:
            supplier = Supplier(name="Northstar Furnishings (Sample)", currency="USD", safety_stock=1, reserved_stock=0)
            db.add(supplier); db.flush()
        source = ROOT / "sample_data" / "supplier_inventory.csv"
        rows = parse_supplier_file(source.name, source.read_bytes())
        db.query(SupplierProduct).filter_by(supplier_id=supplier.id).delete()
        for row in rows:
            if row.errors: continue
            db.add(SupplierProduct(supplier_id=supplier.id, supplier_sku=row.sku, canonical_sku=row.sku, name=row.name, stock=row.stock, previous_stock=None, reserved=row.reserved, safety_stock_override=row.safety_stock_override, cost=float(row.cost), previous_cost=None, currency=row.currency, source_row_json=str(row.raw)))
        seed = [
            ("gid://shopify/Product/2001", "gid://shopify/ProductVariant/1001", "gid://shopify/InventoryItem/1001", "gid://shopify/Location/1", "CHAIR-001", "Oak dining chair", 20, 89.00),
            ("gid://shopify/Product/2002", "gid://shopify/ProductVariant/1002", "gid://shopify/InventoryItem/1002", "gid://shopify/Location/1", "TABLE-002", "Walnut dining table", 4, 249.00),
            ("gid://shopify/Product/2003", "gid://shopify/ProductVariant/1003", "gid://shopify/InventoryItem/1003", "gid://shopify/Location/1", "LAMP-003", "Brass table lamp", 10, 39.00),
        ]
        for pg, vg, ig, lg, sku, title, qty, price in seed:
            v = db.query(ShopifyVariant).filter_by(variant_gid=vg).first()
            if not v: db.add(ShopifyVariant(product_gid=pg, variant_gid=vg, inventory_item_gid=ig, location_gid=lg, sku=sku, title=title, available=qty, price=price))
        db.commit()
        print(f"Demo ready: supplier id={supplier.id}, {len(rows)} supplier rows, 3 local Shopify variants.")
        print("Use CSV import/reconciliation in the dashboard, or POST /api/suppliers/<id>/reconcile.")
    finally: db.close()
if __name__ == "__main__": main()
