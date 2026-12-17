from typing import Optional
from supabase import Client, create_client

from app.config import settings

_supabase_client: Optional[Client] = None


def get_supabase_client() -> Optional[Client]:
    """Return a singleton server-side Supabase client configured with service role credentials."""
    global _supabase_client
    if not (settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY):
        return None
    if _supabase_client is None:
        _supabase_client = create_client(
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_ROLE_KEY,
        )
    return _supabase_client


def reset_supabase_client() -> None:
    global _supabase_client
    _supabase_client = None
