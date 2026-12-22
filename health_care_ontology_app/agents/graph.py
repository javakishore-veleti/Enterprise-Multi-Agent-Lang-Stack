"""LangGraph assembly: shared state, conditional routing, retry, HITL."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from agents.nodes.execution import execution_node
from agents.nodes.human_gate import human_gate_node, route_after_human
from agents.nodes.ontology import ontology_node
from agents.nodes.planner import planner_node
from agents.nodes.query import query_node
from agents.nodes.response import rejected_node, respond_failed_node, response_node
from agents.nodes.validation import route_after_validation, validation_node
from agents.state import AgentState

from health_care_ontology_app.common.constants.app_exec_constants import SUCCESS
from health_care_ontology_app.common.dtos.hc_dtos import HcAgentCtx






logger = logging.getLogger("healthcare_ontology.agent")

def build_agent_grapht(ctx: HcAgentCtx) -> int:
    graph = StateGraph()

    return SUCCESS