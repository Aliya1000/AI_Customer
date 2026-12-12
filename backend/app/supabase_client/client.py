import sys
from typing import Any
from backend.app.config import get_settings
def get_supabase_client() -> Any:
    """Create the configured live Supabase client or fail at the call site."""
    settings = get_settings()
    supabase_url = (settings.supabase_url or "").strip().strip('"').strip("'")
    raw_key = settings.supabase_service_role_key or settings.supabase_key or ""
    active_key = raw_key.strip().strip('"').strip("'")

    placeholders = ("your_", "your-", "your-project", "placeholder", "...", "<your")
    if (
        not supabase_url
        or not active_key
        or any(marker in supabase_url.lower() or marker in active_key.lower() for marker in placeholders)
    ):
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (or SUPABASE_KEY) are required")

    try:
        # Filter out local project root so local 'supabase/' folder doesn't shadow PyPI package
        from pathlib import Path
        repo_root = str(Path(__file__).resolve().parents[3])
        orig_sys_path = list(sys.path)
        sys.path = [p for p in sys.path if p not in (repo_root, "", ".")]
        try:
            from supabase import Client, create_client
        finally:
            sys.path = orig_sys_path

        client: Client = create_client(supabase_url, active_key)
        return client
    except ImportError as e:
        raise RuntimeError("The Supabase Python package is required") from e
    except Exception as e:
        raise RuntimeError(f"Could not initialize Supabase: {e}") from e
