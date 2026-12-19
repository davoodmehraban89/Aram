from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Aram API"
    environment: str = "development"
    database_url: str = "sqlite:///./aram.db"
    source_store_root: str = "./source_store"
    # R1 (booklet 2.1): backups may only be written inside the local data folder.
    # Empty means "the parent of source_store_root" (the per-user data directory).
    backup_root: str = ""
    pilot_excluded_system_accounts: frozenset[str] = frozenset()
    model_config = SettingsConfigDict(env_prefix="ARAM_", env_file=".env")


@lru_cache
def get_settings() -> Settings:
    return Settings()

