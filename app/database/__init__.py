from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from app.config import get_settings

class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None):
    db_url = url or get_settings().database_url
    kwargs = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    return create_engine(db_url, connect_args=kwargs, pool_pre_ping=True)

engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

def init_db():
    from app.models import (Supplier, SupplierFile, SupplierProduct, SupplierSkuMapping, ShopifyVariant,
        ReconciliationRun, ExceptionRecord, ApprovalRequest, ShopifyUpdateLog,
        OrderRecord, AuditLog)
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
