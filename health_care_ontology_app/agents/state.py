from mimetypes import init
from typing import Any, Literal, Optional, TypedDict

QueryType = Literal["cypher", "sparql", "ontology_only"]
RunStatus = Literal[
    "pending",
    "planning",
    "retrieving",
    "generating",
    "validating",
    "awaiting_approval",
    "executing",
    "responding",
    "completed",
    "failed",
    "rejected",
]

class AgentState(TypedDict, total=False):
    
    # Identity & Session
    thread_id: str
    session_id: str
    question: str
    tenant_id: str
    ontology_id: str
    ontology_version: str
    user_id: str

    # Planner Outputs
    plan: list[str]
    query_type: QueryType
    reasoning: str
    require_human_approval: bool
    max_retries: int

    # Ontology Retrieval
    ontology_context: str
    retrieved_concepts: list[dict[str, Any]]
    memory_context: str
    hybrid_meta: dict[str, Any]

    # Query Generation
    draft_query: str
    query_attempts: int

    # Validation
    validation_ok: bool
    validation_error: Optional[str]
    validation_stage: Optional[str]
    validated_query: str

    # Human in the Loop
    human_decision: Optional[Literal["approved", "rejected", "skipped"]]
    human_feedback: Optional[str]

    # Execution
    results: list[Any]
    execution_error: Optional[str]

    # Response
    answer: str
    citations: list[str]
    status: RunStatus
    errors: list[str]
    trace: list[str]
    cost_usd: float
    blocked: bool
    guardrail_flags: list[str]
    




    

