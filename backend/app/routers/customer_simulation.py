"""FastAPI router for Customer Simulation Agent module."""

import base64
import json
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, Query, status

try:
    from backend.app.schemas.customer_simulation import (
        KBSuggestionsResponse,
        SimulationConfigResponse,
        SimulationDashboardStatsSchema,
        SimulationMessageSchema,
        SimulationSessionCreate,
        SimulationSessionSchema,
        SimulationStartResponse,
        SimulationTurnResponse,
        TraineeMessageRequest,
    )
    from backend.app.services.customer_simulation_service import CustomerSimulationService
except ImportError:
    from app.schemas.customer_simulation import (
        KBSuggestionsResponse,
        SimulationConfigResponse,
        SimulationDashboardStatsSchema,
        SimulationMessageSchema,
        SimulationSessionCreate,
        SimulationSessionSchema,
        SimulationStartResponse,
        SimulationTurnResponse,
        TraineeMessageRequest,
    )
    from app.services.customer_simulation_service import CustomerSimulationService

router = APIRouter(prefix="/customer-simulation", tags=["Customer Simulation Agent"])


def get_simulation_service() -> CustomerSimulationService:
    return CustomerSimulationService()


def _extract_sub_from_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        padded = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))
        sub = payload.get("sub")
        if isinstance(sub, str) and sub.strip():
            return sub.strip()[:128]
    except Exception:
        return None
    return None


def resolve_trainee_user_id(
    authorization: Optional[str] = Header(default=None),
    x_trainee_id: Optional[str] = Header(default=None),
) -> str:
    """Resolves user-specific session scope from JWT sub or X-Trainee-ID header."""
    jwt_sub = _extract_sub_from_bearer(authorization)
    if jwt_sub:
        return jwt_sub
    if x_trainee_id:
        sanitized = re.sub(r"[^a-zA-Z0-9._-]", "", x_trainee_id.strip())
        if sanitized:
            return sanitized[:64]
    return "default-trainee"


@router.get(
    "/config",
    status_code=status.HTTP_200_OK,
    response_model=SimulationConfigResponse,
    summary="Get scenarios, personalities, difficulties, and OpenAI availability",
)
def get_simulation_config(
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationConfigResponse:
    return service.get_config()


@router.get(
    "/dashboard",
    status_code=status.HTTP_200_OK,
    response_model=SimulationDashboardStatsSchema,
    summary="Get interactive simulation dashboard stats, scores, and progress",
)
def get_simulation_dashboard(
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationDashboardStatsSchema:
    return service.get_dashboard_stats(user_id=user_id)


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=SimulationSessionSchema,
    summary="Create a new customer simulation session with generated customer profile",
)
def create_simulation_session(
    payload: SimulationSessionCreate,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationSessionSchema:
    return service.create_session(payload, user_id=user_id)


@router.get(
    "/sessions",
    status_code=status.HTTP_200_OK,
    response_model=List[SimulationSessionSchema],
    summary="List previous customer simulation sessions for the current user",
)
def list_simulation_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> List[SimulationSessionSchema]:
    return service.list_sessions(user_id=user_id, limit=limit, status_filter=status_filter)


@router.get(
    "/sessions/{simulation_id}",
    status_code=status.HTTP_200_OK,
    response_model=SimulationSessionSchema,
    summary="Retrieve a simulation session with customer profile and messages",
)
def get_simulation_session(
    simulation_id: str,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationSessionSchema:
    return service.get_session(simulation_id, user_id=user_id)


@router.post(
    "/sessions/{simulation_id}/start",
    status_code=status.HTTP_200_OK,
    response_model=SimulationStartResponse,
    summary="Start a simulation session and generate the opening AI customer message",
)
def start_simulation_session(
    simulation_id: str,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationStartResponse:
    return service.start_simulation(simulation_id, user_id=user_id)


@router.post(
    "/sessions/{simulation_id}/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=SimulationTurnResponse,
    summary="Send trainee message and generate contextual AI customer reply",
)
def send_simulation_message(
    simulation_id: str,
    payload: TraineeMessageRequest,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationTurnResponse:
    return service.send_trainee_message(simulation_id, payload, user_id=user_id)


@router.get(
    "/sessions/{simulation_id}/messages",
    status_code=status.HTTP_200_OK,
    response_model=List[SimulationMessageSchema],
    summary="Retrieve conversation message history for a simulation session",
)
def list_simulation_messages(
    simulation_id: str,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> List[SimulationMessageSchema]:
    return service.get_messages(simulation_id, user_id=user_id)


@router.post(
    "/sessions/{simulation_id}/continue",
    status_code=status.HTTP_200_OK,
    response_model=SimulationSessionSchema,
    summary="Continue or resume a simulation session",
)
def continue_simulation_session(
    simulation_id: str,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationSessionSchema:
    return service.continue_session(simulation_id, user_id=user_id)


@router.post(
    "/sessions/{simulation_id}/end",
    status_code=status.HTTP_200_OK,
    response_model=SimulationSessionSchema,
    summary="End an active simulation session and generate performance evaluation",
)
def end_simulation_session(
    simulation_id: str,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> SimulationSessionSchema:
    return service.end_session(simulation_id, user_id=user_id)


@router.get(
    "/sessions/{simulation_id}/kb-suggestions",
    status_code=status.HTTP_200_OK,
    response_model=KBSuggestionsResponse,
    summary="Get Knowledge Base suggestions and 1-click reply drafts for an active simulation",
)
async def get_simulation_kb_suggestions(
    simulation_id: str,
    user_id: str = Depends(resolve_trainee_user_id),
    service: CustomerSimulationService = Depends(get_simulation_service),
) -> KBSuggestionsResponse:
    return await service.get_kb_suggestions(simulation_id, user_id=user_id)
