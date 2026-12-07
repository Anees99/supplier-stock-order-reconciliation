import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app, require_auth
from app.models import ShopifyVariant, ApprovalRequest, ShopifyUpdateLog

@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread":False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    def override_db():
        db = TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_auth] = lambda: None
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear(); Base.metadata.drop_all(engine); engine.dispose()

def test_react_dashboard_is_served_when_built(client):
    built_index = Path(__file__).resolve().parents[1] / "frontend" / "dist" / "index.html"
    if not built_index.is_file():
        pytest.skip("Build the React dashboard with npm run build to test static serving")
    response = client.get("/")
    assert response.status_code == 200
    assert "Stockroom" in response.text

def test_full_local_import_reconcile_and_dry_run(client, monkeypatch):
    from app.config import get_settings
    cfg = get_settings(); monkeypatch.setattr(cfg, "supplier_freshness_hours", 48); monkeypatch.setattr(cfg, "dry_run", True)
    created = client.post("/api/suppliers", data={"name":"Test Supplier", "currency":"USD", "safety_stock":1, "reserved_stock":0})
    assert created.status_code == 200
    sid = created.json()["id"]
    # Seed a local Shopify snapshot so the end-to-end test has no external credentials.
    from app.database import SessionLocal
    db = next(app.dependency_overrides[get_db]())
    db.add(ShopifyVariant(product_gid="gid://shopify/Product/1", variant_gid="gid://shopify/ProductVariant/1", inventory_item_gid="gid://shopify/InventoryItem/1", location_gid="gid://shopify/Location/1", sku="A-1", title="Demo item", available=9, price=20))
    db.commit(); db.close()
    content = b"SKU,Name,Stock,Reserved Stock,Cost\nA-1,Demo item,5,0,8.00\n"
    imported = client.post(f"/api/suppliers/{sid}/import", files={"file":("feed.csv",content,"text/csv")})
    assert imported.status_code == 200 and imported.json()["valid_rows"] == 1
    result = client.post(f"/api/suppliers/{sid}/reconcile")
    assert result.status_code == 200
    assert any(f["type"] == "supplier_stock_reduction" and f["proposed_value"] == "4" for f in result.json()["findings"])
    # The same reconciliation may create an exception history row, but the same proposed write is not duplicated.
    second = client.post(f"/api/suppliers/{sid}/reconcile")
    assert second.status_code == 200
    db = next(app.dependency_overrides[get_db]())
    approvals = db.query(ApprovalRequest).all()
    assert len(approvals) == 1 and approvals[0].status == "pending"
    db.close()
    approval_id = approvals[0].id
    decision = client.post(f"/api/approvals/{approval_id}/decide", data={"decision":"approve", "actor":"test"})
    assert decision.json()["status"] == "approved"
    preview = client.post("/api/approvals/apply?dry_run=false")
    assert preview.status_code == 200 and preview.json()["dry_run"] is True
    db = next(app.dependency_overrides[get_db]())
    assert db.query(ShopifyUpdateLog).count() == 1
    assert db.query(ShopifyUpdateLog).first().outcome == "dry_run"
    db.close()

def test_protected_routes_are_guarded_when_token_missing():
    # The require_auth dependency is covered directly here to avoid a persistent app database.
    from fastapi import HTTPException
    from app.config import get_settings
    settings = get_settings(); previous = settings.api_auth_token; settings.api_auth_token = "test-key"
    try:
        with pytest.raises(HTTPException) as exc: require_auth("Bearer wrong")
        assert exc.value.status_code == 401
        require_auth("Bearer test-key")
    finally: settings.api_auth_token = previous
