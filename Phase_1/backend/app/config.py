import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    """All settings come from environment variables. Nothing is hard-coded."""

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_key: str = ""
    highlightly_api_key: str = ""
    football_data_org_key: str = ""
    cron_secret: str = ""

    @classmethod
    def from_env(cls) -> "Config":
        get = lambda name: os.environ.get(name, "").strip()
        return cls(
            supabase_url=get("SUPABASE_URL").rstrip("/"),
            supabase_anon_key=get("SUPABASE_ANON_KEY"),
            supabase_service_key=get("SUPABASE_SERVICE_KEY"),
            highlightly_api_key=get("HIGHLIGHTLY_API_KEY"),
            football_data_org_key=get("FOOTBALL_DATA_ORG_KEY"),
            cron_secret=get("CRON_SECRET"),
        )
