import csv, hashlib, io, json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, File, Form, HTTPException, UploadFile, Header
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.config import get_settings
from app.database import get_db, init_db
from app.models import Supplier, SupplierFile, SupplierProduct, SupplierSkuMapping, ShopifyVariant, ReconciliationRun, ExceptionRecord, ApprovalRequest, ShopifyUpdateLog, AuditLog, OrderRecord
from app.ingestion.files import parse_supplier_file, duplicate_skus
from app.reconciliation.engine import reconcile, check_paid_orders
from app.adapters.shopify import ShopifyAdmin, ShopifyError
from app.services.audit import record
from app.approvals.policy import is_live_write_allowed, update_idempotency_key

@asynccontextmanager
async def lifespan(_app):
    init_db()
    yield

app = FastAPI(title="Supplier Stock & Order Reconciliation", version="0.1.0", description="Local-first inventory reconciliation API; Shopify writes are approval-gated and dry-run by default.", lifespan=lifespan)

def require_auth(authorization: str | None = Header(default=None)):
    token = get_settings().api_auth_token
    if not token: raise HTTPException(503, "Set API_AUTH_TOKEN before using protected operations")
    if authorization != f"Bearer {token}": raise HTTPException(401, "Invalid or missing bearer token")

def _sku_aliases(supplier):
    try: return json.loads(supplier.aliases_json or "{}")
    except json.JSONDecodeError: return {}

def _shopify_adapter():
    try: return ShopifyAdmin()
    except ShopifyError as exc: raise HTTPException(503, str(exc))

@app.get("/health")
def health(): return {"status": "ok", "shopify_configured": get_settings().has_shopify, "mode": "dry-run" if get_settings().dry_run else "live"}

@app.get("/api/overview", dependencies=[Depends(require_auth)])
def overview(db: Session = Depends(get_db)):
    open_rows = db.scalars(select(ExceptionRecord).where(ExceptionRecord.status == "open")).all()
    files = db.query(SupplierFile).count()
    latest = db.scalar(select(SupplierFile).order_by(SupplierFile.imported_at.desc()))
    latest_run = db.scalar(select(ReconciliationRun).order_by(ReconciliationRun.started_at.desc()))
    failed_updates = db.query(ShopifyUpdateLog).filter(ShopifyUpdateLog.outcome == "failed").count()
    return {"suppliers": db.query(Supplier).count(), "products_monitored": db.query(ShopifyVariant).count(), "shopify_configured": get_settings().has_shopify,
      "open_exceptions": len(open_rows), "inventory_discrepancies": sum(e.type.startswith("supplier_stock_") for e in open_rows),
      "price_changes": sum(e.type in {"supplier_price_increase", "supplier_price_decrease"} for e in open_rows),
      "pending_approvals": db.query(ApprovalRequest).filter(ApprovalRequest.status == "pending").count(),
      "unfulfillable_paid_orders": sum(e.type == "paid_order_stock_shortage" for e in open_rows),
      "successful_imports": db.query(SupplierFile).filter(SupplierFile.status == "accepted").count(),
      "products_checked_last_run": json.loads(latest_run.summary_json or "{}").get("products", 0) if latest_run else 0,
      "failed_updates": failed_updates,
      "last_sync": latest.imported_at.isoformat() if files and latest else None}

@app.post("/api/suppliers", dependencies=[Depends(require_auth)])
def create_supplier(name: str = Form(...), currency: str = Form("USD"), safety_stock: int | None = Form(None), reserved_stock: int = Form(0), price_increase_threshold: float = Form(0.10), price_decrease_threshold: float = Form(0.10), db: Session = Depends(get_db)):
    if safety_stock is None: safety_stock = get_settings().default_safety_stock
    if safety_stock < 0 or reserved_stock < 0: raise HTTPException(422, "Buffers must be non-negative")
    if not (0 <= price_increase_threshold <= 10 and 0 <= price_decrease_threshold <= 10): raise HTTPException(422, "Price thresholds must be between 0 and 10 as decimal ratios")
    if db.scalar(select(Supplier).where(Supplier.name == name.strip())): raise HTTPException(409, "Supplier already exists")
    s = Supplier(name=name.strip(), currency=currency.upper(), safety_stock=safety_stock, reserved_stock=reserved_stock, price_increase_threshold=price_increase_threshold, price_decrease_threshold=price_decrease_threshold)
    db.add(s); db.flush(); record(db, "supplier_created", "supplier", s.id, {"name": s.name}); db.commit()
    return {"id": s.id, "name": s.name, "currency": s.currency}

@app.get("/api/suppliers", dependencies=[Depends(require_auth)])
def suppliers(db: Session = Depends(get_db)):
    return [{"id": s.id, "name": s.name, "currency": s.currency, "safety_stock": s.safety_stock, "reserved_stock": s.reserved_stock, "price_increase_threshold": s.price_increase_threshold, "price_decrease_threshold": s.price_decrease_threshold, "enabled": s.enabled} for s in db.scalars(select(Supplier)).all()]

@app.post("/api/suppliers/{supplier_id}/mappings", dependencies=[Depends(require_auth)])
def set_sku_mapping(supplier_id: int, supplier_sku: str = Form(...), shopify_sku: str = Form(...), actor: str = Form("operator"), db: Session = Depends(get_db)):
    supplier = db.get(Supplier, supplier_id)
    if not supplier: raise HTTPException(404, "Supplier not found")
    source, target = supplier_sku.strip(), shopify_sku.strip()
    if not source or not target: raise HTTPException(422, "Both supplier_sku and shopify_sku are required")
    aliases = _sku_aliases(supplier); aliases[source] = target; supplier.aliases_json = json.dumps(aliases, sort_keys=True)
    mapping = db.scalar(select(SupplierSkuMapping).where(SupplierSkuMapping.supplier_id == supplier_id, SupplierSkuMapping.supplier_sku == source))
    if mapping: mapping.canonical_sku = target; mapping.match_type = "manual"
    else: db.add(SupplierSkuMapping(supplier_id=supplier_id, supplier_sku=source, canonical_sku=target, match_type="manual"))
    product = db.scalar(select(SupplierProduct).where(SupplierProduct.supplier_id == supplier_id, SupplierProduct.supplier_sku == source))
    if product: product.canonical_sku = target
    record(db, "sku_mapping_set", "supplier", supplier_id, {"supplier_sku": source, "shopify_sku": target}, actor); db.commit()
    return {"supplier_id": supplier_id, "supplier_sku": source, "shopify_sku": target, "match_type": "manual"}

@app.post("/api/suppliers/{supplier_id}/import", dependencies=[Depends(require_auth)])
async def import_supplier_file(supplier_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    cfg = get_settings(); supplier = db.get(Supplier, supplier_id)
    if not supplier: raise HTTPException(404, "Supplier not found")
    filename = file.filename or "upload"
    if not filename.lower().endswith((".csv", ".xlsx", ".xlsm")): raise HTTPException(415, "Only CSV and XLSX files are supported")
    content = await file.read(cfg.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > cfg.max_upload_mb * 1024 * 1024: raise HTTPException(413, "Upload exceeds configured size limit")
    try: rows = parse_supplier_file(filename, content)
    except ValueError as exc: raise HTTPException(422, str(exc))
    sha = hashlib.sha256(content).hexdigest()
    prior = db.scalar(select(SupplierFile).where(SupplierFile.supplier_id == supplier_id, SupplierFile.sha256 == sha))
    if prior: return {"file_id": prior.id, "status": "duplicate_file", "rows": prior.row_count, "errors": prior.error_count}
    duplicates = duplicate_skus(rows)
    previous_products = {p.supplier_sku: p for p in db.scalars(select(SupplierProduct).where(SupplierProduct.supplier_id == supplier_id)).all()}
    errs = sum(bool(r.errors) for r in rows) + sum(1 for r in rows if r.sku in duplicates)
    valid_count = 0
    seen = set()
    for row in rows:
        if row.errors or row.sku in duplicates: continue
        old = previous_products.get(row.sku)
        values = {"canonical_sku": _sku_aliases(supplier).get(row.sku, row.sku), "name": row.name,
          "previous_stock": old.stock if old else None, "stock": row.stock, "reserved": row.reserved,
          "safety_stock_override": row.safety_stock_override,
          "previous_cost": old.cost if old else None, "cost": float(row.cost) if row.cost is not None else None,
          "currency": row.currency or supplier.currency, "source_row_json": json.dumps(row.raw, default=str), "updated_at": datetime.now(timezone.utc)}
        if old:
            for key, value in values.items(): setattr(old, key, value)
        else:
            db.add(SupplierProduct(supplier_id=supplier_id, supplier_sku=row.sku, **values))
        canonical_sku = values["canonical_sku"]
        mapping = db.scalar(select(SupplierSkuMapping).where(SupplierSkuMapping.supplier_id == supplier_id, SupplierSkuMapping.supplier_sku == row.sku))
        if mapping: mapping.canonical_sku = canonical_sku; mapping.match_type = "alias" if canonical_sku != row.sku else "exact"
        else: db.add(SupplierSkuMapping(supplier_id=supplier_id, supplier_sku=row.sku, canonical_sku=canonical_sku, match_type="alias" if canonical_sku != row.sku else "exact"))
        seen.add(row.sku)
        valid_count += 1
    for sku, old in previous_products.items():
        if sku not in seen: db.delete(old)
    sf = SupplierFile(supplier_id=supplier_id, filename=filename, sha256=sha, row_count=len(rows), error_count=errs,
                      status="accepted_with_errors" if errs else "accepted", message=f"{valid_count} valid rows; {errs} invalid or duplicate rows")
    db.add(sf); db.flush()
    recorded_duplicates = set()
    for row in rows:
        if row.sku in duplicates:
            if row.sku not in recorded_duplicates:
                db.add(ExceptionRecord(supplier_id=supplier_id, sku=row.sku, type="duplicate_sku", severity="high", description="Supplier file contains this SKU more than once.", recommended_action="Resolve duplicate rows and re-import.")); recorded_duplicates.add(row.sku)
        elif row.errors:
            db.add(ExceptionRecord(supplier_id=supplier_id, sku=row.sku, type="invalid_supplier_row", severity="high", description="; ".join(row.errors), recommended_action="Correct this supplier row and re-import."))
    if errs == 0:
        db.query(ExceptionRecord).filter(ExceptionRecord.supplier_id == supplier_id, ExceptionRecord.status == "open", ExceptionRecord.type.in_(["duplicate_sku", "invalid_supplier_row", "supplier_feed_has_errors"])).update({"status": "resolved"}, synchronize_session=False)
    record(db, "supplier_file_imported", "supplier_file", sf.id, {"supplier_id": supplier_id, "filename": filename, "sha256": sha, "row_count": len(rows), "error_count": errs}); db.commit(); db.refresh(sf)
    return {"file_id": sf.id, "status": sf.status, "rows": len(rows), "valid_rows": valid_count, "errors": errs, "duplicate_skus": sorted(duplicates)}

@app.post("/api/suppliers/{supplier_id}/reconcile", dependencies=[Depends(require_auth)])
def run_reconciliation(supplier_id: int, db: Session = Depends(get_db)):
    supplier = db.get(Supplier, supplier_id)
    if not supplier: raise HTTPException(404, "Supplier not found")
    run = ReconciliationRun(supplier_id=supplier_id); db.add(run); db.flush()
    last_file = db.scalar(select(SupplierFile).where(SupplierFile.supplier_id == supplier_id).order_by(SupplierFile.imported_at.desc()))
    if not last_file: raise HTTPException(409, "Import a supplier file before reconciliation")
    imported_at = last_file.imported_at
    if imported_at.tzinfo is None: imported_at = imported_at.replace(tzinfo=timezone.utc)
    stale = imported_at < datetime.now(timezone.utc) - timedelta(hours=get_settings().supplier_freshness_hours)
    variants = db.scalars(select(ShopifyVariant)).all()
    if not variants and get_settings().has_shopify:
        fetched = _shopify_adapter().list_variants(get_settings().shopify_location_id or None)
        for v in fetched:
            row = db.scalar(select(ShopifyVariant).where(ShopifyVariant.variant_gid == v["variant_gid"]))
            if not row: row = ShopifyVariant(**v); db.add(row)
            else:
                for k, val in v.items(): setattr(row, k, val)
        db.flush(); variants = db.scalars(select(ShopifyVariant)).all()
    products = db.scalars(select(SupplierProduct).where(SupplierProduct.supplier_id == supplier_id)).all()
    mappings = db.scalars(select(SupplierSkuMapping).where(SupplierSkuMapping.supplier_id == supplier_id)).all()
    tracked_skus = {m.canonical_sku for m in mappings} or {p.canonical_sku or p.supplier_sku for p in products}
    scoped_variants = [v for v in variants if v.sku in tracked_skus]
    findings = reconcile(products, scoped_variants, _sku_aliases(supplier), supplier.safety_stock, supplier.reserved_stock, supplier.price_increase_threshold, supplier.price_decrease_threshold)
    if stale:
        from app.reconciliation.engine import Finding
        findings.append(Finding("stale_supplier_data", "high", "", f"Supplier data is older than {get_settings().supplier_freshness_hours} hours.", "Request a fresh supplier feed before approving inventory changes."))
    if last_file.error_count:
        from app.reconciliation.engine import Finding
        findings.append(Finding("supplier_feed_has_errors", "high", "", f"The latest supplier import contains {last_file.error_count} invalid or duplicate rows.", "Resolve feed errors and import a clean file before approving inventory updates."))
    valid_by_sku = {p.canonical_sku or p.supplier_sku: max(0, int(p.stock or 0) - int(p.reserved or 0) - int(p.safety_stock_override if p.safety_stock_override is not None else supplier.safety_stock) - supplier.reserved_stock) for p in products if p.stock is not None}
    if get_settings().has_shopify:
        orders = _shopify_adapter().list_unfulfilled_paid_orders()
        findings.extend(check_paid_orders(orders, valid_by_sku, _sku_aliases(supplier), eligible_skus=tracked_skus))
        for order in orders:
            db.merge(OrderRecord(order_gid=order["id"], order_name=order["name"], financial_status=order["financial_status"], fulfillment_status=order["fulfillment_status"], line_items_json=json.dumps(order["line_items"])))
    for f in findings:
        ex = ExceptionRecord(run_id=run.id, supplier_id=supplier_id, sku=f.sku, type=f.type, severity=f.severity, description=f.description, recommended_action=f.recommended_action)
        db.add(ex)
        if not stale and not last_file.error_count and f.type in {"supplier_stock_increase", "supplier_stock_reduction"} and f.proposed_value.isdigit():
            matching = [v for v in variants if v.sku == f.sku]
            if len(matching) == 1 and matching[0].inventory_item_gid and matching[0].location_gid:
                key = update_idempotency_key(supplier_id, matching[0].variant_gid, matching[0].location_gid, int(f.proposed_value), last_file.sha256)
                if not db.scalar(select(ApprovalRequest).where(ApprovalRequest.idempotency_key == key)):
                    db.add(ApprovalRequest(supplier_id=supplier_id, sku=f.sku, target_gid=matching[0].inventory_item_gid, location_gid=matching[0].location_gid, previous_value=f.previous_value, proposed_value=f.proposed_value, reason=f.description, idempotency_key=key))
    run.status = "completed"; run.finished_at = datetime.now(timezone.utc); run.summary_json = json.dumps({"products": len(products), "findings": len(findings), "stale": stale})
    record(db, "reconciliation_completed", "run", run.id, {"finding_count": len(findings), "stale": stale}); db.commit()
    return {"run_id": run.id, "products_checked": len(products), "findings": [f.__dict__ for f in findings], "stale_feed": stale}

@app.get("/api/products", dependencies=[Depends(require_auth)])
def products(db: Session = Depends(get_db)):
    variants = db.scalars(select(ShopifyVariant).order_by(ShopifyVariant.sku)).all()
    result=[]
    for v in variants:
        supplier = db.scalar(select(SupplierProduct).where(SupplierProduct.canonical_sku == v.sku).order_by(SupplierProduct.updated_at.desc()))
        supplier_name = db.get(Supplier, supplier.supplier_id).name if supplier else None
        result.append({"sku": v.sku, "title": v.title, "supplier": supplier_name, "shopify_stock": v.available, "shopify_price": v.price, "supplier_stock": supplier.stock if supplier else None, "supplier_cost": supplier.cost if supplier else None, "supplier_updated_at": supplier.updated_at.isoformat() if supplier else None})
    return result

@app.get("/api/exceptions", dependencies=[Depends(require_auth)])
def exceptions(status: str | None = "open", db: Session = Depends(get_db)):
    q = select(ExceptionRecord).order_by(ExceptionRecord.created_at.desc())
    if status: q = q.where(ExceptionRecord.status == status)
    return [{"id": e.id, "type": e.type, "severity": e.severity, "sku": e.sku, "description": e.description, "recommended_action": e.recommended_action, "status": e.status, "created_at": e.created_at.isoformat()} for e in db.scalars(q).all()]

@app.get("/api/orders", dependencies=[Depends(require_auth)])
def orders(db: Session = Depends(get_db)):
    rows = db.scalars(select(OrderRecord).order_by(OrderRecord.created_at.desc())).all()
    return [{"order_number": o.order_name, "payment_status": o.financial_status, "fulfillment_status": o.fulfillment_status,
      "line_items": json.loads(o.line_items_json or "[]"), "created_at": o.created_at.isoformat()} for o in rows]

@app.post("/api/prices/propose", dependencies=[Depends(require_auth)])
def propose_selling_price(sku: str = Form(...), price: str = Form(...), actor: str = Form("operator"), db: Session = Depends(get_db)):
    cfg = get_settings()
    if not cfg.allow_price_updates: raise HTTPException(403, "Set ALLOW_PRICE_UPDATES=true explicitly before proposing Shopify selling-price changes")
    try:
        amount = Decimal(price)
        if not amount.is_finite() or amount < 0: raise ValueError()
    except Exception: raise HTTPException(422, "price must be a finite non-negative decimal")
    matches = db.scalars(select(ShopifyVariant).where(ShopifyVariant.sku == sku.strip())).all()
    if len(matches) != 1: raise HTTPException(409, "SKU must resolve to exactly one Shopify variant")
    variant = matches[0]
    if not variant.product_gid: raise HTTPException(409, "Shopify product ID is missing; sync the Shopify catalog first")
    proposed = format(amount, "f")
    approval = ApprovalRequest(supplier_id=None, sku=variant.sku, action="set_price", product_gid=variant.product_gid,
      target_gid=variant.variant_gid, previous_value=str(variant.price or ""), proposed_value=proposed,
      reason="Operator-proposed Shopify selling-price change. This is separate from supplier cost.",
      idempotency_key=hashlib.sha256(f"manual-price:{variant.variant_gid}:{proposed}:{datetime.now(timezone.utc).isoformat()}".encode()).hexdigest())
    db.add(approval); db.flush(); record(db, "selling_price_change_proposed", "approval", approval.id, {"sku": variant.sku, "previous": approval.previous_value, "proposed": proposed}, actor); db.commit()
    return {"approval_id": approval.id, "sku": variant.sku, "previous_value": approval.previous_value, "proposed_value": proposed, "status": approval.status}

@app.get("/api/approvals", dependencies=[Depends(require_auth)])
def approvals(status: str | None = "pending", db: Session = Depends(get_db)):
    q = select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc())
    if status: q = q.where(ApprovalRequest.status == status)
    return [{"id": a.id, "sku": a.sku, "action": a.action, "previous_value": a.previous_value, "proposed_value": a.proposed_value, "reason": a.reason, "status": a.status} for a in db.scalars(q).all()]

@app.post("/api/approvals/{approval_id}/decide", dependencies=[Depends(require_auth)])
def decide(approval_id: int, decision: str = Form(...), actor: str = Form("operator"), note: str = Form(""), db: Session = Depends(get_db)):
    if decision not in {"approve", "reject"}: raise HTTPException(422, "Decision must be approve or reject")
    approval = db.get(ApprovalRequest, approval_id)
    if not approval: raise HTTPException(404, "Approval not found")
    if approval.status != "pending": raise HTTPException(409, f"Approval is already {approval.status}")
    approval.status = "approved" if decision == "approve" else "rejected"; approval.decided_at = datetime.now(timezone.utc); approval.decided_by = actor; approval.decision_note = note
    record(db, f"approval_{decision}", "approval", approval.id, {"sku": approval.sku, "previous": approval.previous_value, "proposed": approval.proposed_value, "note": note}, actor); db.commit()
    return {"id": approval.id, "status": approval.status}

@app.post("/api/approvals/decide-group", dependencies=[Depends(require_auth)])
def decide_group(ids: str = Form(...), decision: str = Form(...), actor: str = Form("operator"), note: str = Form(""), db: Session = Depends(get_db)):
    if decision not in {"approve", "reject"}: raise HTTPException(422, "Decision must be approve or reject")
    try: approval_ids = sorted(set(int(x.strip()) for x in ids.split(",") if x.strip()))
    except ValueError: raise HTTPException(422, "ids must be comma-separated integer approval IDs")
    if not approval_ids: raise HTTPException(422, "At least one approval ID is required")
    items = [db.get(ApprovalRequest, aid) for aid in approval_ids]
    if any(a is None for a in items): raise HTTPException(404, "One or more approvals were not found")
    if any(a.status != "pending" for a in items): raise HTTPException(409, "All approvals must be pending")
    for a in items:
        a.status = "approved" if decision == "approve" else "rejected"; a.decided_at = datetime.now(timezone.utc); a.decided_by = actor; a.decision_note = note
        record(db, f"approval_{decision}", "approval", a.id, {"sku": a.sku, "note": note}, actor)
    db.commit()
    return {"decision": decision, "count": len(items), "ids": approval_ids}

@app.post("/api/approvals/apply", dependencies=[Depends(require_auth)])
def apply_approvals(dry_run: bool = True, db: Session = Depends(get_db)):
    cfg = get_settings()
    approved = db.scalars(select(ApprovalRequest).where(ApprovalRequest.status == "approved").order_by(ApprovalRequest.id)).all()
    live = bool(approved) and all(is_live_write_allowed(a.status, dry_run, cfg.dry_run) for a in approved)
    results=[]
    shopify = _shopify_adapter() if live and approved else None
    for a in approved:
        if not live:
            db.add(ShopifyUpdateLog(approval_id=a.id, sku=a.sku, outcome="dry_run", dry_run=True, request_summary=json.dumps({"inventory_item_gid": a.target_gid, "location_gid": a.location_gid, "expected": a.previous_value, "target": a.proposed_value}), response_summary="No Shopify write performed."))
            results.append({"approval_id": a.id, "sku": a.sku, "status": "dry_run"}); continue
        try:
            if a.action == "set_inventory":
                result = shopify.set_inventory(a.target_gid, a.location_gid, int(a.proposed_value), int(a.previous_value), a.idempotency_key)
            elif a.action == "set_price":
                if not cfg.allow_price_updates:
                    results.append({"approval_id": a.id, "sku": a.sku, "status": "blocked", "error": "Set ALLOW_PRICE_UPDATES=true explicitly before applying selling-price changes."})
                    db.add(ShopifyUpdateLog(approval_id=a.id, sku=a.sku, outcome="blocked", dry_run=False, request_summary="set_price", response_summary="Price updates are disabled."))
                    continue
                result = shopify.set_variant_price(a.product_gid, a.target_gid, a.proposed_value)
            else:
                results.append({"approval_id": a.id, "sku": a.sku, "status": "blocked", "error": f"Unsupported approval action: {a.action}"})
                continue
            a.status = "applied"
            db.add(ShopifyUpdateLog(approval_id=a.id, sku=a.sku, outcome="success", dry_run=False, request_summary=json.dumps({"target": a.proposed_value, "idempotency_key": a.idempotency_key}), response_summary=json.dumps(result, default=str)))
            results.append({"approval_id": a.id, "sku": a.sku, "status": "applied"})
        except (ShopifyError, ValueError, TypeError) as exc:
            db.add(ShopifyUpdateLog(approval_id=a.id, sku=a.sku, outcome="failed", dry_run=False, request_summary="Inventory set", response_summary=str(exc)))
            results.append({"approval_id": a.id, "sku": a.sku, "status": "failed", "error": str(exc)})
    record(db, "approved_changes_processed", "approval_batch", "", {"count": len(results), "dry_run": not live}); db.commit()
    return {"dry_run": not live, "results": results}

@app.post("/api/shopify/sync", dependencies=[Depends(require_auth)])
def sync_shopify(db: Session = Depends(get_db)):
    if not get_settings().has_shopify: raise HTTPException(503, "Set SHOPIFY_SHOP_DOMAIN and SHOPIFY_ADMIN_TOKEN")
    try: variants = _shopify_adapter().list_variants(get_settings().shopify_location_id or None)
    except ShopifyError as exc: raise HTTPException(502, str(exc))
    for v in variants:
        row = db.scalar(select(ShopifyVariant).where(ShopifyVariant.variant_gid == v["variant_gid"]))
        if row:
            for k, val in v.items(): setattr(row, k, val)
        else: db.add(ShopifyVariant(**v))
    record(db, "shopify_sync_completed", "shop", get_settings().shopify_shop_domain, {"variants": len(variants)}); db.commit()
    return {"variants_synced": len(variants)}

@app.get("/api/reports/products.csv", dependencies=[Depends(require_auth)])
def product_report(db: Session = Depends(get_db)):
    data = products(db); buffer = io.StringIO(); writer = csv.DictWriter(buffer, fieldnames=["sku", "title", "supplier", "supplier_stock", "shopify_stock", "supplier_cost", "shopify_price", "supplier_updated_at"]); writer.writeheader(); writer.writerows(data)
    return StreamingResponse(iter([buffer.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=product-reconciliation.csv"})

@app.get("/api/reports/products.xlsx", dependencies=[Depends(require_auth)])
def product_report_xlsx(db: Session = Depends(get_db)):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    rows = products(db); workbook = Workbook(); sheet = workbook.active; sheet.title = "Stock Reconciliation"
    headers = ["SKU", "Product", "Supplier", "Supplier Stock", "Shopify Stock", "Supplier Cost", "Shopify Selling Price", "Supplier Feed Updated"]
    sheet.append(headers)
    for cell in sheet[1]: cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor="243B53")
    for row in rows: sheet.append([row["sku"], row["title"], row["supplier"], row["supplier_stock"], row["shopify_stock"], row["supplier_cost"], row["shopify_price"], row["supplier_updated_at"]])
    sheet.freeze_panes = "A2"; sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        letter = column[0].column_letter; sheet.column_dimensions[letter].width = min(38, max(14, max(len(str(c.value or "")) for c in column) + 2))
    buffer = io.BytesIO(); workbook.save(buffer); buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=product-reconciliation.xlsx"})

@app.get("/api/logs", dependencies=[Depends(require_auth)])
def logs(db: Session = Depends(get_db)):
    audits = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)).all()
    updates = db.scalars(select(ShopifyUpdateLog).order_by(ShopifyUpdateLog.created_at.desc()).limit(100)).all()
    return [{"kind": "audit", "time": a.created_at.isoformat(), "action": a.action, "entity": f"{a.entity_type}:{a.entity_id}", "details": a.details_json} for a in audits] + [{"kind": "shopify_update", "time": u.created_at.isoformat(), "action": u.outcome, "entity": u.sku, "details": u.response_summary} for u in updates]

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if (FRONTEND_DIST / "index.html").is_file():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="dashboard")
