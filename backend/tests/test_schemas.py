import pytest
from pydantic import ValidationError
from backend.app.schemas.agent_outputs import (
    CustomerSimulationOutput,
    TurnAnalysis,
    KnowledgeRecommendationOutput,
    TurnOutput,
)
from backend.app.schemas.knowledge import (
    KnowledgeDocCreate,
    KnowledgeDocDeleteResponse,
    KnowledgeDocResponse,
)
from backend.app.schemas.message import (
    MessageCreate,
    MessageResponse,
    SendMessageResponse,
)
from backend.app.schemas.product import ProductCreate, ProductResponse
from backend.app.schemas.report import CoachingReportCreate, CoachingReportResponse
from backend.app.schemas.session import (
    PersonaType,
    SessionCreate,
    SessionResponse,
    SessionUpdate,
)


# ==============================================================================
# 1. Product Schemas
# ==============================================================================


def test_product_create_and_response_valid():
    create_dto = ProductCreate(
        product_name="AeroSound Pro ANC Headphones",
        product_description="Wireless ANC headphones with 1-year warranty.",
        product_category="Audio Hardware",
    )
    assert create_dto.product_id is None
    assert create_dto.product_name == "AeroSound Pro ANC Headphones"

    resp = ProductResponse(
        product_id="PRD-01",
        product_name=create_dto.product_name,
        product_description=create_dto.product_description,
        product_category=create_dto.product_category,
    )
    dumped = resp.model_dump()
    assert dumped["product_id"] == "PRD-01"
    assert resp.model_dump_json() is not None


def test_product_create_empty_fields_fail():
    with pytest.raises(ValidationError):
        ProductCreate(
            product_name="",
            product_description="Some desc",
            product_category="Hardware",
        )

    with pytest.raises(ValidationError):
        ProductCreate(
            product_name="Some Name",
            product_description="",
            product_category="Hardware",
        )


# ==============================================================================
# 2. Session Schemas
# ==============================================================================


def test_session_create_defaults_and_valid():
    session_data = SessionCreate(
        interaction_mode="simulator",
        product_name="PulseWatch S4",
        customer_scenario="Battery draining too fast after update",
    )
    assert session_data.interaction_mode == "simulator"
    assert session_data.persona == "Patient"
    assert session_data.product_context == ""
    assert session_data.emotional_progression is None
    assert session_data.replay_transcript is None


def test_session_create_invalid_mode_fails():
    with pytest.raises(ValidationError):
        SessionCreate(
            interaction_mode="invalid_mode",  # type: ignore
            product_name="PulseWatch S4",
            customer_scenario="Battery draining",
        )


def test_session_create_empty_strings_fail():
    with pytest.raises(ValidationError):
        SessionCreate(
            interaction_mode="manual",
            product_name="",
            customer_scenario="Scenario",
        )
    with pytest.raises(ValidationError):
        SessionCreate(
            interaction_mode="manual",
            product_name="Product",
            customer_scenario="",
        )


def test_session_create_whitespace_strings_fail():
    with pytest.raises(ValidationError):
        SessionCreate(
            interaction_mode="manual",
            product_name="   ",
            customer_scenario="Scenario",
        )
    with pytest.raises(ValidationError):
        SessionCreate(
            interaction_mode="manual",
            product_name="Product",
            customer_scenario="   ",
        )
    with pytest.raises(ValidationError):
        SessionUpdate(customer_scenario="   ")


def test_session_create_persona_validation():
    for persona in ["Angry", "Confused", "Impatient", "Patient", "Standard"]:
        sess = SessionCreate(
            interaction_mode="simulator",
            product_name="PulseWatch S4",
            customer_scenario="Battery draining",
            persona=persona,  # type: ignore
        )
        assert sess.persona == persona

    with pytest.raises(ValidationError):
        SessionCreate(
            interaction_mode="simulator",
            product_name="PulseWatch S4",
            customer_scenario="Battery draining",
            persona="TotallyInvalidPersona",  # type: ignore
        )

    with pytest.raises(ValidationError):
        SessionUpdate(persona="InvalidPersona")  # type: ignore


def test_session_update_valid_and_invalid():
    upd = SessionUpdate(status="completed", customer_scenario="Updated scenario")
    assert upd.status == "completed"
    assert upd.persona is None

    with pytest.raises(ValidationError):
        SessionUpdate(status="unknown_status")  # type: ignore


def test_session_response_full_serialization():
    data = {
        "session_id": "SES-2026-0001",
        "interaction_mode": "simulator",
        "product_name": "AeroSound Pro ANC Headphones",
        "product_context": "Purchased 14 days ago.",
        "customer_scenario": "Cracked left earcup",
        "persona": "Angry",
        "status": "active",
        "created_at": "2026-11-21T09:15:00Z",
    }
    resp = SessionResponse(**data)
    assert resp.session_id == "SES-2026-0001"
    assert resp.status == "active"
    assert resp.initial_turn is None


def test_agent_output_schemas_validate_turn_contracts():
    simulation = CustomerSimulationOutput(
        customer_message="My watch battery drains quickly.",
        turn_number=1,
        current_emotion="worried",
        conversation_state="continuing",
    )
    analysis = TurnAnalysis(
        intent="technical_problem",
        emotion="worried",
        frustration_level=4,
        satisfaction_trend="stable",
        confidence=0.9,
        reasoning="The customer describes a battery problem.",
    )
    knowledge = KnowledgeRecommendationOutput(
        query_used="watch battery draining after update",
        no_relevant_result=True,
    )
    output = TurnOutput(
        message_id="MSG-1",
        turn_number=1,
        customer_simulation=simulation,
        turn_analysis=analysis,
        knowledge_recommendation=knowledge,
    )
    assert output.turn_analysis.frustration_level == 4
    assert output.knowledge_recommendation.recommendations == []


# ==============================================================================
# 3. Message Schemas
# ==============================================================================


def test_message_create_valid_and_defaults():
    msg = MessageCreate(message_text="Hello, how can I help you?")
    assert msg.sender == "employee"
    assert msg.message_text == "Hello, how can I help you?"

    cust_msg = MessageCreate(sender="customer", message_text="My order is broken")
    assert cust_msg.sender == "customer"


def test_message_create_invalid_sender_or_empty_text():
    with pytest.raises(ValidationError):
        MessageCreate(sender="admin", message_text="Hi")  # type: ignore

    with pytest.raises(ValidationError):
        MessageCreate(sender="customer", message_text="")


def test_message_response_and_send_message_response():
    saved = MessageResponse(
        message_id="MSG-001",
        session_id="SES-2026-0001",
        sender="employee",
        message_text="We apologize for the inconvenience.",
        timestamp="2026-11-21T09:16:00Z",
    )
    reply = MessageResponse(
        message_id="MSG-002",
        session_id="SES-2026-0001",
        sender="customer",
        message_text="Thank you, my order is #ORD-1234.",
        timestamp="2026-11-21T09:16:15Z",
    )

    send_resp = SendMessageResponse(
        saved_message=saved,
        simulated_customer_reply=reply,
    )
    assert send_resp.saved_message.message_id == "MSG-001"
    assert send_resp.simulated_customer_reply.sender == "customer"
    assert send_resp.turn_output is None


# ==============================================================================
# 4. Knowledge Document Schemas
# ==============================================================================


def test_knowledge_doc_create_valid():
    doc = KnowledgeDocCreate(
        filename="troubleshooting_guide.pdf",
        file_type="PDF",
    )
    assert doc.processing_status == "pending"
    assert doc.storage_path is None


def test_knowledge_doc_create_invalid_status_or_empty_filename():
    with pytest.raises(ValidationError):
        KnowledgeDocCreate(
            filename="",
            file_type="PDF",
        )
    with pytest.raises(ValidationError):
        KnowledgeDocCreate(
            filename="guide.pdf",
            file_type="PDF",
            processing_status="unsupported",  # type: ignore
        )


def test_knowledge_doc_response_and_delete_response():
    resp = KnowledgeDocResponse(
        document_id="DOC-101",
        filename="warranty_policy.pdf",
        file_type="PDF",
        upload_time="2026-11-15T10:00:00Z",
        processing_status="indexed",
        storage_path="DOC-101/warranty_policy.pdf",
    )
    assert resp.document_id == "DOC-101"

    del_resp = KnowledgeDocDeleteResponse(document_id="DOC-101")
    assert del_resp.deleted is True
    assert del_resp.document_id == "DOC-101"


# ==============================================================================
# 5. Coaching Report Schemas
# ==============================================================================


def test_coaching_report_create_valid_and_defaults():
    rep = CoachingReportCreate(
        session_id="SES-2026-0001",
        conversation_summary="Customer requested replacement for cracked earcup.",
        evaluation_score=85,
    )
    assert rep.customer_sentiment == "Neutral"
    assert rep.evaluation_score == 85
    assert rep.strengths == []
    assert rep.areas_for_improvement == []


def test_coaching_report_score_boundary_conditions():
    # Boundary 0
    r0 = CoachingReportCreate(
        session_id="SES-0",
        conversation_summary="Summary",
        evaluation_score=0,
    )
    assert r0.evaluation_score == 0

    # Boundary 100
    r100 = CoachingReportCreate(
        session_id="SES-100",
        conversation_summary="Summary",
        evaluation_score=100,
    )
    assert r100.evaluation_score == 100

    # Below 0
    with pytest.raises(ValidationError):
        CoachingReportCreate(
            session_id="SES-neg",
            conversation_summary="Summary",
            evaluation_score=-1,
        )

    # Above 100
    with pytest.raises(ValidationError):
        CoachingReportCreate(
            session_id="SES-high",
            conversation_summary="Summary",
            evaluation_score=101,
        )


def test_coaching_report_response_full_fixture():
    data = {
        "report_id": "REP-0001",
        "session_id": "SES-2026-0001",
        "conversation_summary": "Customer reported physical damage on arrival.",
        "customer_sentiment": "Angry (High Escalation Risk)",
        "evaluation_score": 84,
        "employee_evaluation": "Good empathy and quick response.",
        "strengths": ["Acknowledged defect quickly", "Offered replacement"],
        "areas_for_improvement": ["State 48-hour SLA upfront"],
        "recommendations": ["Follow DOA replacement workflow"],
        "recommended_replies": ["I apologize and will ship a replacement today."],
    }
    resp = CoachingReportResponse(**data)
    assert resp.report_id == "REP-0001"
    assert len(resp.strengths) == 2
    assert resp.evaluation_score == 84



# Per-turn agent output schema contracts

def test_turn_output_schema_validates_agent_results():
    simulation = CustomerSimulationOutput(
        customer_message="The watch battery drains after the update.", turn_number=1,
        current_emotion="worried", conversation_state="continuing",
    )
    analysis = TurnAnalysis(
        intent="technical_problem", emotion="worried", frustration_level=4,
        satisfaction_trend="stable", confidence=0.9,
        reasoning="The customer reports a battery issue after an update.",
    )
    knowledge = KnowledgeRecommendationOutput(
        query_used="watch battery drains after update",
        recommendations=[{
            "chunk_id": "chunk-1", "title": "Battery Support", "source": "watch-guide.pdf",
            "snippet": "Restart the watch after installing an update.", "relevance_score": 0.8,
            "type": "troubleshooting", "reason": "Describes recovery after an update.",
        }],
        no_relevant_result=False,
    )
    result = TurnOutput(
        message_id="MSG-1", turn_number=1, customer_simulation=simulation,
        turn_analysis=analysis, knowledge_recommendation=knowledge,
    )
    assert result.turn_analysis.intent == "technical_problem"
    assert result.knowledge_recommendation.recommendations[0].relevance_score == 0.8


def test_turn_analysis_rejects_out_of_range_frustration():
    with pytest.raises(ValidationError):
        TurnAnalysis(
            intent="other", emotion="calm", frustration_level=11,
            satisfaction_trend="stable", confidence=0.5, reasoning="Invalid level",
        )
