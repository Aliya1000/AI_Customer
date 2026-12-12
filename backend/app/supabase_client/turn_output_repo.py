from typing import Any, Dict, List, Optional

from backend.app.supabase_client.client import get_supabase_client


class TurnOutputRepository:
    """Persists all three agent outputs atomically for one customer message."""

    def __init__(self, client: Optional[Any] = None):
        self._client = client

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    def save_turn_output(self, record: Dict[str, Any]) -> Dict[str, Any]:
        response = self.client.table("agent_turn_outputs").insert(record).execute()
        return response.data[0] if response.data else record

    def list_for_session(self, session_id: str) -> List[Dict[str, Any]]:
        response = (
            self.client.table("agent_turn_outputs")
            .select("*")
            .eq("session_id", session_id)
            .order("turn_number")
            .execute()
        )
        return response.data or []


turn_output_repo = TurnOutputRepository()
