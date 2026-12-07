from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    database_url: str = "sqlite:///./reconciliation.db"
    api_auth_token: str = ""
    max_upload_mb: int = 10
    supplier_freshness_hours: int = 48
    default_safety_stock: int = 0
    dry_run: bool = True
    allow_price_updates: bool = False
    shopify_shop_domain: str = ""
    shopify_admin_token: str = ""
    shopify_api_version: str = "2026-10"
    shopify_location_id: str = ""
    @property
    def has_shopify(self) -> bool:
        return bool(self.shopify_shop_domain and self.shopify_admin_token)

@lru_cache
def get_settings() -> Settings:
    return Settings()
