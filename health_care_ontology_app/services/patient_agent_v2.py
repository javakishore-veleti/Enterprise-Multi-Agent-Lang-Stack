"""Patient agent v2 (LangGraph): the model chooses tools one step at a time.

Loop: plan (the LLM picks one tool) -> act (the tool runs) -> plan again, until
the model picks finish or MAX_STEPS is reached. Then answer (the LLM writes from
the observations) and check (the LLM confirms the answer stays within them).

What is different from v1
- The model picks a tool and reads its result before the next step.
- The schema (labels, relationships, properties) is read from Neo4j with
  db.labels(), db.relationshipTypes() and db.schema.nodeTypeProperties(). There
  is no hand-written copy.
- An answer the check cannot tie to the observations is replaced by a safe message.

Safety is the same as v1: reads only, every query is bound to the patient ID,
and the model never chooses which patient is read.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
import time
import uuid
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from core.metrics_llm import agent_run_timer, llm_timer, record_check, record_guardrail, record_step
from enterprise.observability import trace_span, traced
from services import patient_agent_common as common
from services import patient_quality

MAX_STEPS = 4
MAX_CYPHER_ATTEMPTS = 2
ROWS_FOR_PROMPT = 20
PROMPT_CHARS = 8000
SCHEMA_TTL_SECONDS = 300.0
DEFAULT_LIMIT = 50

TOOLS: dict[str, str] = {
    "patient_facts": "this patient's stored values and diagnoses. Args: none.",
    "diagnosis_lookup": "this patient's diagnoses whose name or code contains a term. Args: term (string).",
    "concept_search": "ontology concepts closest in meaning to the question. Args: none.",
    "run_cypher": "write one read-only Cypher query for this patient. Use only when the tools above cannot answer. Args: hint (string, optional).",
    "finish": "enough has been gathered to answer. Args: none.",
}

DIAGNOSIS_LOOKUP_CYPHER = """
MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d:Diagnosis)
WHERE toLower(coalesce(d.name, '')) CONTAINS toLower($term) OR toLower(coalesce(d.code, '')) = toLower($term)
RETURN d.code AS code, d.name AS name
ORDER BY name
LIMIT 50
"""

_SCHEMA_CACHE: dict[str, Any] = {"at": 0.0, "value": None}


class AgentStateV2(TypedDict, total=False):
    question: str
    patient_id: str
    schema: dict
    observations: list[dict]
    steps: int
    next_tool: str
    next_args: dict
    answer: str
    draft_answer: str
    supported: bool | None
    check_reason: str
    trace: list[str]
    gate: dict
    input_rejected: bool
    suggestions: list[str]
    timings: dict


# ---------------------------------------------------------------- schema

def load_schema(run_query: Callable[[str, dict], list[dict]], *, now: Callable[[], float] = time.monotonic) -> dict:
    """Read labels, relationship types and properties from Neo4j. Cached for SCHEMA_TTL_SECONDS."""
    cached = _SCHEMA_CACHE
    if cached["value"] is not None and now() - cached["at"] < SCHEMA_TTL_SECONDS:
        return cached["value"]
    labels = [r["label"] for r in run_query("CALL db.labels() YIELD label RETURN label", {})]
    rels = [r["relationshipType"] for r in run_query(
        "CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType", {})]
    props: dict[str, set] = {label: set() for label in labels}
    for r in run_query(
        "CALL db.schema.nodeTypeProperties() YIELD nodeType, propertyName RETURN nodeType, propertyName", {}
    ):
        label = str(r.get("nodeType") or "").lstrip(":").strip("`")
        if label in props and r.get("propertyName"):
            props[label].add(r["propertyName"])
    value = {"labels": {label: sorted(p) for label, p in props.items()}, "relationships": sorted(rels)}
    cached["at"] = now()
    cached["value"] = value
    return value


def schema_text(schema: dict) -> str:
    lines = ["Node labels and their properties (read from the database):"]
    for label, props in sorted(schema.get("labels", {}).items()):
        lines.append(f"- {label}: " + (", ".join(props) if props else "no properties"))
    lines.append("Relationship types: " + (", ".join(schema.get("relationships", [])) or "none"))
    return "\n".join(lines)


# ------------------------------------------------------------ validation

def validate_cypher_v2(cypher: str, schema: dict) -> str | None:
    """None if the query is acceptable. Otherwise the reason it was rejected."""
    text = " ".join((cypher or "").split())
    if not text:
        return "The query is empty."
    if common.WRITE_WORDS.search(text):
        return "The query uses a write or procedure keyword. Only reads are allowed."
    if not re.match(r"^(MATCH|OPTIONAL\s+MATCH|WITH)\b", text, re.I):
        return "The query must start with MATCH."
    if "$patient_id" not in text:
        return "The query must filter on the parameter $patient_id."
    if not re.search(r"patient_id\s*:\s*\$patient_id|p\.patient_id\s*=\s*\$patient_id", text):
        return "The query must bind the patient with patient_id = $patient_id."
    known_labels = schema.get("labels", {})
    for label in re.findall(r"\(\s*\w*\s*:\s*(\w+)", text):
        if label not in known_labels:
            return f"There is no node label '{label}' in the database."
    known_rels = set(schema.get("relationships", []))
    for rel in re.findall(r"\[\s*\w*\s*:\s*(\w+)", text):
        if rel not in known_rels:
            return f"There is no relationship '{rel}' in the database."
    bindings = dict(re.findall(r"\((\w+)\s*:\s*(\w+)", text))
    for var, prop in re.findall(r"\b(\w+)\.(\w+)\b", text):
        label = bindings.get(var)
        if label and prop not in known_labels.get(label, []):
            return f"{label} has no property '{prop}'."
    return None


# ----------------------------------------------------------------- prompts

def _obs_text(observations: list[dict]) -> str:
    items = []
    for o in observations:
        result = dict(o.get("result") or {})
        if isinstance(result.get("rows"), list):
            result["rows"] = result["rows"][:ROWS_FOR_PROMPT]
        items.append({"step": o.get("step"), "tool": o.get("tool"), "args": o.get("args"), "result": result})
    return json.dumps(items, default=str)[:PROMPT_CHARS]


def _planner_prompt(state: AgentStateV2) -> str:
    tools = "\n".join(f"- {name}: {desc}" for name, desc in TOOLS.items())
    observed = _obs_text(state.get("observations", [])) if state.get("observations") else "none yet"
    return (
        "You answer one question about ONE patient by choosing tools, one at a time. "
        "Do not repeat a call that already appears in the observations.\n"
        "Available tools:\n" + tools + "\n\n"
        + schema_text(state["schema"]) + "\n\n"
        "Observations so far (JSON): " + observed + "\n"
        "Question: " + state["question"] + "\n"
        "Use only words that appear in the question for search terms.\n"
        'Reply with JSON only: {"tool": "<tool name>", "args": {...}}'
    )


def _cypher_prompt(question: str, schema: dict, hint: str, last_error: str | None) -> str:
    extra = ""
    if hint:
        extra += "\nHint: " + hint
    if last_error:
        extra += "\nYour previous query was rejected: " + last_error + "\nWrite a corrected query."
    return (
        "You write one read-only Cypher query for a Neo4j graph.\n"
        + schema_text(schema) + "\n"
        "Rules:\n"
        "- Start from (p:Patient {patient_id: $patient_id}) and use the parameter $patient_id exactly.\n"
        "- Read only: MATCH, OPTIONAL MATCH, WITH, RETURN. No write or procedure keywords.\n"
        "- Use only the labels, relationships and properties listed above.\n"
        "- Return at most " + str(DEFAULT_LIMIT) + " rows.\n"
        + extra + "\n"
        "Question: " + question + "\n"
        'Reply with JSON only: {"cypher": "..."}'
    )


def _answer_prompt(state: AgentStateV2) -> str:
    return (
        "Answer the question using only the observations below. "
        "If a lookup returned zero rows, say directly that nothing matching was recorded for this patient. "
        "If the observations do not contain the answer, say so. "
        "A null value means the value is not recorded. "
        "If an observation has a quality result and the question asks how good, complete or sound the record is, "
        "say how many criteria are met out of the total, name the missing ones, and use no other standard. "
        "Keep it to 1 to 3 sentences.\n\n"
        "Question: " + state["question"] + "\n"
        "Observations (JSON): " + _obs_text(state.get("observations", [])) + "\n"
        "Answer:"
    )


def _check_prompt(state: AgentStateV2) -> str:
    return (
        "Check the answer against the observations. Every fact in the answer must appear in the observations. "
        "A statement that something is not recorded is supported when a lookup for it returned zero rows.\n"
        'Reply with JSON only: {"supported": true or false, "reason": "short reason"}\n\n'
        "Observations (JSON): " + _obs_text(state.get("observations", [])) + "\n"
        "Answer: " + state.get("draft_answer", "")
    )


SUGGESTION_COUNT = 10
REJECT_INTRO = "That is not a question about this patient. Try one of these, based on this patient's record:"


def _record(run_query: Callable[[str, dict], list[dict]], patient_id: str) -> dict:
    """The patient's stored values and diagnoses (one fixed read). Empty when the read fails."""
    try:
        rows = run_query(common.PATIENT_CONTEXT_CYPHER, {"patient_id": patient_id})
    except Exception:
        return {}
    return dict(rows[0]) if rows else {}


def _record_facts(record: dict) -> dict:
    """Only the facts that have values, so questions can name them."""
    facts = {k: record.get(k) for k in ("treatment", "department", "record_type", "gender", "admitted_on", "branch_code")}
    facts = {k: v for k, v in facts.items() if v not in (None, "")}
    diagnoses = [d.get("name") for d in record.get("diagnoses") or [] if isinstance(d, dict) and d.get("name")]
    if diagnoses:
        facts["diagnoses"] = diagnoses
    return facts


def fallback_questions(facts: dict) -> list[str]:
    """Questions built from the record's own values, used when the model gives no usable list."""
    questions = ["What diagnoses does this patient have?"]
    if facts.get("diagnoses"):
        questions.append(f"Is {facts['diagnoses'][0]} recorded for this patient?")
    if facts.get("treatment"):
        questions.append(f"Was {facts['treatment']} recorded as the treatment?")
    if facts.get("department"):
        questions.append("Which department was this patient treated in?")
    if facts.get("branch_code"):
        questions.append("Which branch is this patient at?")
    if facts.get("admitted_on"):
        questions.append("When was this patient admitted?")
    if facts.get("record_type") or facts.get("gender"):
        questions.append("What is the record type and gender?")
    questions.append("Summarise this patient in one sentence.")
    return questions[:SUGGESTION_COUNT]


def _suggestion_prompt(facts: dict) -> str:
    return (
        f"Write {SUGGESTION_COUNT} short questions a clinician could ask about this patient. "
        "Use only the facts in the record below. Each question must be answerable from the record "
        "and should name a value from it. Vary them across diagnoses, treatment, department, branch, "
        "admission, record type and gender.\n"
        'Reply with JSON only: {"questions": ["...", "..."]}\n\n'
        "Record (JSON): " + json.dumps(facts, default=str)[:PROMPT_CHARS] + "\n"
    )


def suggest_questions(facts: dict, generate_json: Callable[[str], dict]) -> list[str]:
    """Up to ten questions from the record. Falls back to record-based questions if the model fails."""
    try:
        out = generate_json(_suggestion_prompt(facts))
        raw = out.get("questions") if isinstance(out, dict) else None
    except Exception:
        raw = None
    cleaned: list[str] = []
    for item in raw if isinstance(raw, list) else []:
        text = str(item).strip()
        if not text:
            continue
        if not text.endswith("?"):
            text = text.rstrip(".") + "?"
        if 5 <= len(text) <= 200 and text not in cleaned:
            cleaned.append(text)
    if len(cleaned) < 3:
        return fallback_questions(facts)
    return cleaned[:SUGGESTION_COUNT]


def rejection_reply(
    patient_id: str,
    run_query: Callable[[str, dict], list[dict]],
    generate_json: Callable[[str], dict],
) -> tuple[str, list[str]]:
    """The reply for input that is not a question: an intro and questions from this patient's record."""
    facts = _record_facts(_record(run_query, patient_id))
    return REJECT_INTRO, suggest_questions(facts, generate_json)


def _gate_prompt(question: str) -> str:
    return (
        "Decide whether the text below asks for something about one patient's record "
        "(diagnoses, treatment, department, branch, admission, record type, gender, or a summary). "
        "Accept any question or request, however it is phrased, including broad or vague ones. "
        "Examples to accept: \"How good is this patient?\", \"Tell me about this patient\", \"Anything unusual?\", \"Diagnoses please\". "
        "Reject only text that asks for nothing. Examples to reject: \"Great\", \"thanks\", \"ok\".\n"
        'Reply with JSON only: {"is_question": true or false, "reason": "short reason"}\n\n'
        "Text: " + question + "\n"
    )


# ------------------------------------------------------------------- tools

def _summary(result: dict) -> str:
    if "error" in result:
        return "error: " + str(result["error"])
    if "rows" in result:
        return f"{len(result['rows'])} row(s)"
    return "ok"


def run_tool(tool: str, args: dict, ctx: dict) -> dict:
    """Run one tool. Every tool is bound to the patient ID from ctx."""
    pid = ctx["patient_id"]
    run_query = ctx["run_query"]
    if tool == "patient_facts":
        rows = run_query(common.PATIENT_CONTEXT_CYPHER, {"patient_id": pid})
        result = {"rows": rows}
        if rows:
            result["quality"] = patient_quality.evaluate(rows[0])
        return result
    if tool == "diagnosis_lookup":
        term = str(args.get("term", "")).strip()
        if not term:
            return {"error": "term is required"}
        return {"rows": run_query(DIAGNOSIS_LOOKUP_CYPHER, {"patient_id": pid, "term": term})}
    if tool == "concept_search":
        vector = ctx["embed"](ctx["question"])
        if not vector:
            return {"error": "embedding unavailable"}
        return {"rows": run_query(common.CONCEPT_CYPHER, {"index": common.CONCEPT_INDEX, "k": common.CONCEPT_K, "vector": vector})}
    if tool == "run_cypher":
        hint = str(args.get("hint", "")).strip()
        last_error: str | None = None
        cypher = ""
        for _ in range(MAX_CYPHER_ATTEMPTS):
            with llm_timer("run_cypher"):
                out = ctx["generate_json"](_cypher_prompt(ctx["question"], ctx["schema"], hint, last_error))
            cypher = str(out.get("cypher", "")).strip()
            if "LIMIT" not in cypher.upper():
                cypher = f"{cypher} LIMIT {DEFAULT_LIMIT}"
            last_error = validate_cypher_v2(cypher, ctx["schema"])
            if last_error is None:
                return {"cypher": cypher, "rows": run_query(cypher, {"patient_id": pid})}
        return {"cypher": cypher, "error": f"no safe query after {MAX_CYPHER_ATTEMPTS} attempts: {last_error}"}
    return {}


# ------------------------------------------------------------------- graph

def _timed(name: str, fn: Callable[[AgentStateV2], dict]) -> Callable[[AgentStateV2], dict]:
    """Adds this node's seconds to state['timings'] (repeated nodes add up)."""
    def wrapper(state: AgentStateV2) -> dict:
        start = time.perf_counter()
        out = fn(state)
        elapsed = time.perf_counter() - start
        nodes = dict(state.get("timings") or {})
        nodes[name] = round(nodes.get(name, 0.0) + elapsed, 3)
        before = list(state.get("trace") or [])
        after = list(out.get("trace", before))
        if len(after) > len(before):
            after[-1] = f"{after[-1]} ({elapsed:.2f}s)"
        else:
            after.append(f"{name} ({elapsed:.2f}s)")
        return {**out, "timings": nodes, "trace": after}
    return wrapper


def build_patient_agent_v2(
    *,
    generate_json: Callable[[str], dict],
    answer_text: Callable[[str], str],
    run_query: Callable[[str, dict], list[dict]],
    embed: Callable[[str], list[float] | None],
    classify: Callable[[str], dict] | None = None,
):
    @traced("agent.v2.plan")
    def plan(state: AgentStateV2) -> dict:
        trace = [*state.get("trace", [])]
        if int(state.get("steps") or 0) >= MAX_STEPS:
            trace.append("plan:step-limit")
            return {"next_tool": "finish", "next_args": {}, "trace": trace}
        observations = state.get("observations", [])
        if not observations:
            # Policy: the patient's own stored values are always read first.
            trace.append("plan:patient_facts(first step)")
            return {"next_tool": "patient_facts", "next_args": {}, "trace": trace}
        # The stored record already came back with rows: the planner would only
        # ask for the same record again, so the model is not called.
        facts = [o for o in observations if o.get("tool") == "patient_facts"]
        if facts and (facts[0].get("result") or {}).get("rows"):
            trace.append("plan:finish-record-read (model skipped)")
            return {"next_tool": "finish", "next_args": {}, "trace": trace}
        try:
            with llm_timer("plan"):
                out = generate_json(_planner_prompt(state))
        except Exception as exc:
            trace.append(f"plan:error:{type(exc).__name__}")
            return {"next_tool": "finish", "next_args": {}, "trace": trace}
        tool = str(out.get("tool", "")).strip()
        args = out.get("args") if isinstance(out.get("args"), dict) else {}
        if tool not in TOOLS:
            trace.append(f"plan:invalid-tool:{tool or 'empty'}")
            tool = "finish"
        if tool == "diagnosis_lookup":
            term = str(args.get("term", "")).strip().lower()
            if not term or term not in state["question"].lower():
                trace.append("plan:term-not-in-question")
                tool = "finish"
        if tool != "finish" and any(o.get("tool") == tool and (o.get("args") or {}) == args for o in observations):
            trace.append(f"plan:repeat:{tool}")
            tool = "finish"
        trace.append(f"plan:{tool}")
        return {"next_tool": tool, "next_args": args, "trace": trace}

    def act(state: AgentStateV2) -> dict:
        step = int(state.get("steps") or 0) + 1
        tool = state["next_tool"]
        args = state.get("next_args") or {}
        ctx = {
            "patient_id": state["patient_id"], "question": state["question"], "schema": state["schema"],
            "run_query": run_query, "embed": embed, "generate_json": generate_json,
        }
        record_step(tool)
        with trace_span("agent.v2.act", {"agent.tool": tool, "agent.step": step}) as sp:
            try:
                result = run_tool(tool, args, ctx)
            except Exception as exc:
                result = {"error": f"{type(exc).__name__}: {exc}"}
            if sp is not None and isinstance(result.get("rows"), list):
                sp.set_attribute("agent.rows", len(result["rows"]))
        observation = {"step": step, "tool": tool, "args": args, "result": result}
        return {
            "observations": [*state.get("observations", []), observation],
            "steps": step,
            "trace": [*state.get("trace", []), f"act:{tool}:{_summary(result)}"],
        }

    @traced("agent.v2.answer")
    def answer(state: AgentStateV2) -> dict:
        with llm_timer("answer"):
            text = answer_text(_answer_prompt(state)).strip()
        return {"draft_answer": text, "answer": text, "trace": [*state.get("trace", []), "answer"]}

    @traced("agent.v2.check")
    def check(state: AgentStateV2) -> dict:
        trace = [*state.get("trace", [])]
        try:
            with llm_timer("check"):
                out = generate_json(_check_prompt(state))
        except Exception as exc:
            trace.append(f"check:error:{type(exc).__name__}")
            record_check("unchecked")
            return {"supported": None, "check_reason": "The check did not run.", "trace": trace}
        supported = bool(out.get("supported"))
        record_check("supported" if supported else "not_supported")
        from opentelemetry import trace as otel_trace

        otel_trace.get_current_span().set_attribute("agent.supported", supported)
        trace.append(f"check:{'supported' if supported else 'not-supported'}")
        if supported:
            return {"supported": True, "check_reason": str(out.get("reason", "")), "trace": trace}
        return {
            "supported": False,
            "check_reason": str(out.get("reason", "")),
            "answer": "I could not confirm this answer from the patient's records. The steps below show what was found.",
            "trace": trace,
        }

    def route_after_plan(state: AgentStateV2) -> str:
        return "answer" if state.get("next_tool") == "finish" else "act"

    @traced("agent.v2.gate")
    def gate(state: AgentStateV2) -> dict:
        trace = [*state.get("trace", [])]
        try:
            with llm_timer("gate"):
                out = classify(_gate_prompt(state["question"]))
        except Exception as exc:
            # Fail open: a broken check must not block a user's question. The planner and answer check still run.
            trace.append(f"gate:fallback:{type(exc).__name__}")
            return {"gate": {"mode": "llm", "is_question": None, "reason": "The LLM check did not run.", "fallback": True}, "trace": trace}
        is_question = bool(out.get("is_question"))
        trace.append("gate:question" if is_question else "gate:not-a-question")
        gate_info = {"mode": "llm", "is_question": is_question, "reason": str(out.get("reason", "")), "fallback": False}
        return {"gate": gate_info, "trace": trace}

    def reject(state: AgentStateV2) -> dict:
        intro, suggestions = rejection_reply(state["patient_id"], run_query, generate_json)
        return {
            "answer": intro,
            "suggestions": suggestions,
            "supported": None,
            "check_reason": "The input is not a question, so no tools were run.",
            "input_rejected": True,
            "trace": [*state.get("trace", []), "reject:not-a-question"],
        }

    def route_after_gate(state: AgentStateV2) -> str:
        return "reject" if (state.get("gate") or {}).get("is_question") is False else "plan"

    graph = StateGraph(AgentStateV2)
    graph.add_node("plan", _timed("plan", plan))
    graph.add_node("act", _timed("act", act))
    graph.add_node("answer", _timed("answer", answer))
    graph.add_node("check", _timed("check", check))
    graph.add_node("reject", _timed("reject", reject))
    graph.add_conditional_edges("plan", route_after_plan, {"act": "act", "answer": "answer"})
    graph.add_edge("act", "plan")
    graph.add_edge("answer", "check")
    graph.add_edge("check", END)
    if classify is None:
        graph.add_edge(START, "plan")
    else:
        graph.add_node("gate", _timed("gate", gate))
        graph.add_edge(START, "gate")
        graph.add_conditional_edges("gate", route_after_gate, {"plan": "plan", "reject": "reject"})
        graph.add_edge("reject", END)
    return graph.compile()


def _rows_from(observations: list[dict]) -> list[dict]:
    for o in reversed(observations):
        rows = (o.get("result") or {}).get("rows")
        if isinstance(rows, list) and rows:
            return rows
    return []


PATIENT_ID_IN_TEXT = re.compile(r"\bP\d{10,}\b")


def output_verdict(answer: str, patient_id: str) -> str:
    """flag when the answer names a patient ID other than the one in the URL. The answer is kept."""
    others = {m for m in PATIENT_ID_IN_TEXT.findall(answer or "") if m != patient_id.strip()}
    return "flag" if others else "pass"


def ask_patient_agent_v2(
    patient_id: str,
    question: str,
    *,
    schema: dict | None = None,
    generate_json: Callable[[str], dict] | None = None,
    answer_text: Callable[[str], str] | None = None,
    run_query: Callable[[str, dict], list[dict]] | None = None,
    embed: Callable[[str], list[float] | None] | None = None,
    llm_gate: bool = False,
    model: str | None = None,
) -> dict:
    """Run the v2 agent for one patient, timed, with an output check. The answer is never changed by the check."""
    started = time.perf_counter()
    with agent_run_timer("patient_v2"):
        out = _ask_patient_agent_v2_impl(
            patient_id, question, schema=schema, generate_json=generate_json,
            answer_text=answer_text, run_query=run_query, embed=embed, llm_gate=llm_gate, model=model,
        )
    out["model"] = out.get("model") or model or common.default_model()
    out["timings"]["total_seconds"] = round(time.perf_counter() - started, 3)
    verdict = output_verdict(out.get("answer", ""), patient_id)
    record_guardrail("output", verdict)
    out["guardrail"] = {"output": verdict}
    return out


def _ask_patient_agent_v2_impl(
    patient_id: str,
    question: str,
    *,
    schema: dict | None = None,
    generate_json: Callable[[str], dict] | None = None,
    answer_text: Callable[[str], str] | None = None,
    run_query: Callable[[str, dict], list[dict]] | None = None,
    embed: Callable[[str], list[float] | None] | None = None,
    llm_gate: bool = False,
    model: str | None = None,
) -> dict:
    """Run the v2 agent for one patient. Returns the answer, the steps, the query and the rows."""
    model_json, model_text = common.llm_for(model)
    if not llm_gate and not common.looks_like_question(question):
        record_guardrail("input", "block")
        intro, suggestions = rejection_reply(
            patient_id.strip(), run_query or common._neo4j_runner, generate_json or model_json,
        )
        versions = prompt_versions()
        answer_id = uuid.uuid4().hex
        _tag_span(answer_id, versions)
        return {
            "answer_id": answer_id,
            "prompt_versions": versions,
            "question": question.strip(),
            "answer": intro,
            "suggestions": suggestions,
            "timings": {"total_seconds": None, "nodes": {}},
            "draft_answer": None,
            "supported": None,
            "check_reason": "The input is not a question, so no tools were run.",
            "cypher": None,
            "rows": [],
            "attempts": 0,
            "steps": [],
            "trace": ["input:not-a-question"],
            "rejected": False,
            "input_rejected": True,
            "gate": {"mode": "rules", "is_question": False, "reason": "keyword rules", "fallback": False},
        }
    record_guardrail("input", "pass")
    query_fn = run_query or common._neo4j_runner
    json_fn = generate_json or model_json
    graph = build_patient_agent_v2(
        generate_json=json_fn,
        answer_text=answer_text or model_text,
        run_query=query_fn,
        embed=embed or common._default_embed,
        classify=json_fn if llm_gate else None,
    )
    state_schema = schema if schema is not None else load_schema(query_fn)
    final = graph.invoke({
        "question": question.strip(), "patient_id": patient_id.strip(), "schema": state_schema,
        "observations": [], "steps": 0, "trace": [], "timings": {},
    })
    gate_info = final.get("gate") or {"mode": "rules", "is_question": True, "reason": "keyword rules", "fallback": False}
    observations = final.get("observations", [])
    run_cyphers = [o for o in observations if o.get("tool") == "run_cypher"]
    last_cypher = (run_cyphers[-1].get("result") or {}).get("cypher") if run_cyphers else None
    versions = prompt_versions()
    answer_id = uuid.uuid4().hex
    _tag_span(answer_id, versions)
    return {
        "answer_id": answer_id,
        "prompt_versions": versions,
        "question": question.strip(),
        "answer": final.get("answer", ""),
        "draft_answer": final.get("draft_answer"),
        "supported": final.get("supported"),
        "check_reason": final.get("check_reason", ""),
        "cypher": last_cypher,
        "rows": _rows_from(observations),
        "attempts": final.get("steps", 0),
        "steps": [
            {"step": o["step"], "tool": o["tool"], "args": o.get("args") or {}, "summary": _summary(o.get("result") or {})}
            for o in observations
        ],
        "trace": final.get("trace", []),
        "rejected": any("error" in (o.get("result") or {}) for o in run_cyphers),
        "input_rejected": bool(final.get("input_rejected")),
        "suggestions": list(final.get("suggestions") or []),
        "model": model or common.default_model(),
        "timings": {"total_seconds": None, "nodes": dict(final.get("timings") or {})},
        "gate": gate_info,
    }


# Prompt versions: a short hash of each prompt builder's source. Changing a prompt changes its version,
# so feedback can be grouped by the prompt text that produced the answer.
PROMPT_BUILDERS = {
    "gate": _gate_prompt,
    "plan": _planner_prompt,
    "cypher": _cypher_prompt,
    "answer": _answer_prompt,
    "check": _check_prompt,
}


def prompt_versions() -> dict[str, str]:
    return {
        key: hashlib.sha256(inspect.getsource(fn).encode("utf-8")).hexdigest()[:10]
        for key, fn in PROMPT_BUILDERS.items()
    }


PROMPT_VERSIONS = prompt_versions()


def _tag_span(answer_id: str, versions: dict[str, str]) -> None:
    from core.metrics_llm import set_span_attr

    set_span_attr("answer.id", answer_id)
    for key, value in versions.items():
        set_span_attr(f"prompt.version.{key}", value)

