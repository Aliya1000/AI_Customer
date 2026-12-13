import hmac
import logging
from typing import Optional

from fastapi import Header, HTTPException, status

from ..config import settings

logger = logging.getLogger("rag_service.api.auth")


async def authenticate_backend_request(
    x_session_id: Optional[str] = Header(None, alias="X-Session-ID"),
    x_internal_secret: Optional[str] = Header(None, alias="X-Internal-Secret"),
) -> str:
    """Authenticate backend-to-RAG requests without calling the backend."""
    if not x_session_id or not x_session_id.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing 'X-Session-ID' header.",
        )

    configured_secret = settings.rag_internal_secret.strip()
    if not configured_secret:
        logger.error("RAG_INTERNAL_SECRET is not configured")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RAG internal authentication is not configured",
        )
    if not x_internal_secret or not hmac.compare_digest(
        x_internal_secret, configured_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A valid X-Internal-Secret header is required",
        )

    session_id = x_session_id.strip()
    if session_id.upper() == "SYSTEM":
        return "SYSTEM"
    if not session_id.startswith("SES-"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Malformed session ID. Expected format 'SES-...'.",
        )
    return session_id
