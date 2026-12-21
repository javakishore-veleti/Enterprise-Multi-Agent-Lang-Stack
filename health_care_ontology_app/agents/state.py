from typing import TypedDict


class HcAgentState(TypedDict, total=False):
    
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
    query_type: str
    

