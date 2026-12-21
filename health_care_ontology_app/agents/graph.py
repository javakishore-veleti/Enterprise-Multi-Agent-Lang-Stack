from health_care_ontology_app.common.constants.app_exec_constants import SUCCESS
from health_care_ontology_app.common.dtos.hc_dtos import HcAgentCtx
from langgraph.graph import StateGraph, START, END
from 
def build_agent_grapht(ctx: HcAgentCtx) -> int:
    graph = StateGraph()

    return SUCCESS