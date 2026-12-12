from typing import Any, List, Optional

from backend.app.llm.llm_service import LiveLLMService
from backend.app.schemas.agent_outputs import CustomerSimulationOutput


class CustomerSimulator:
    """
    Persona-driven customer simulator service.
    Produces simulated customer replies based on customer persona (Patient, Impatient,
    Confused, Angry, Standard), emotional progression (stable, escalating_to_calm,
    calm_to_frustrated), customer scenario, and conversation history.
    """

    def __init__(self, llm_service: Optional[LiveLLMService] = None):
        self.llm_service = llm_service or LiveLLMService()

    def generate_reply(
        self,
        session: Any,
        messages: Optional[List[Any]] = None,
    ) -> str:
        """
        Generates simulated customer reply adhering to persona and emotional progression.
        Invokes the configured live LLM provider chain.
        """
        return self.llm_service.generate_customer_reply(session, messages)

    def generate_turn(
        self,
        session: Any,
        messages: Optional[List[Any]] = None,
        conversation_summary: str = "",
        turn_number: Optional[int] = None,
    ) -> CustomerSimulationOutput:
        return self.llm_service.generate_customer_turn(
            session=session,
            messages=messages,
            conversation_summary=conversation_summary,
            turn_number=turn_number,
        )
