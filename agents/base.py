"""
OpenAI Agents SDK Core Architecture & Multi-Provider LLM Gateway
================================================================
Implements Agent, Runner, Tool, function_tool, Handoff, Reflection,
and Structured Output mechanisms matching IIT Course Notebooks 1-6.
"""

import os
import sys
import json
import re
import time
import inspect
import threading
import contextvars
from typing import Dict, Any, Optional, List, Callable, Type, Tuple, Union
from pydantic import BaseModel, ValidationError
from core.llm_router import get_router_status, route_llm_call
from database.db import get_db

# Load .env file if present in workspace root or project dir
def _load_env_file():
    env_paths = [
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"),
        os.path.join(os.getcwd(), ".env"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    ]
    for path in env_paths:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            k, v = k.strip(), v.strip()
                            if k and not os.environ.get(k):
                                os.environ[k] = v
            except Exception:
                pass

_load_env_file()

# ==============================================================================
# 1. PROVIDER & API KEY CONFIGURATION (Delegated to core.llm_router)
# ==============================================================================

_TELEMETRY_LOCK = threading.Lock()
_LAST_LLM_TELEMETRY: Dict[str, Any] = {
    "provider": "LocalEngine",
    "model": "Deterministic-SDR-v1",
    "execution_mode": "DEMO_FALLBACK_MODE",
    "latency_ms": 0,
    "tokens_estimate": 0,
    "fallback_chain": [],
}
_TELEMETRY_SINK: contextvars.ContextVar[Optional[List[Dict[str, Any]]]] = contextvars.ContextVar(
    "_telemetry_sink", default=None
)


def begin_telemetry_capture() -> contextvars.Token:
    """Start capturing per-call LLM telemetry in the active context."""
    return _TELEMETRY_SINK.set([])


def consume_telemetry_capture(token: Optional[contextvars.Token] = None) -> Dict[str, Any]:
    """Return aggregated LLM telemetry captured since begin_telemetry_capture."""
    with _TELEMETRY_LOCK:
        calls: List[Dict[str, Any]] = list(_TELEMETRY_SINK.get() or [])
    if token is not None:
        _TELEMETRY_SINK.reset(token)
    else:
        _TELEMETRY_SINK.set(None)
    total_latency = sum(int(c.get("latency_ms", 0)) for c in calls)
    total_tokens = sum(int(c.get("tokens_estimate", 0)) for c in calls)
    providers = list(dict.fromkeys(c.get("provider", "LocalEngine") for c in calls))
    return {
        "total_calls": len(calls),
        "total_latency_ms": total_latency,
        "total_tokens_estimate": total_tokens,
        "providers_used": providers,
        "calls": calls,
    }


def get_last_llm_telemetry() -> Dict[str, Any]:
    with _TELEMETRY_LOCK:
        return dict(_LAST_LLM_TELEMETRY)


def _is_usable_key(val: str) -> bool:
    v = (val or "").strip()
    return len(v) > 20 and not v.lower().startswith("your_")


def _normalize_provider_label(raw_provider: str) -> str:
    p = (raw_provider or "").strip().lower()
    if p == "gemini":
        return "Gemini"
    if p == "groq":
        return "Groq"
    return "LocalEngine"


def get_active_llm_config() -> Tuple[str, str, str, str]:
    """
    Evaluate configured API keys via core.llm_router and return:
    (ProviderName, ModelName, ExecutionMode: 'LIVE_AGENT_EXECUTION' | 'DEMO_FALLBACK_MODE', Reason)
    """
    status = get_router_status()
    explicit_provider = status.get("primary_provider", "gemini")
    gemini_ok = _is_usable_key(os.environ.get("GEMINI_API_KEY", ""))
    groq_ok = _is_usable_key(os.environ.get("GROQ_API_KEY", ""))
    models = status.get("models", {})

    if explicit_provider == "local":
        return "LocalEngine", "Deterministic-SDR-v1", "DEMO_FALLBACK_MODE", "Local deterministic engine mode enabled"

    if explicit_provider == "groq":
        if groq_ok:
            m = models.get("groq_standard", "llama-3.3-70b-versatile")
            return "Groq", m, "LIVE_AGENT_EXECUTION", f"Live Groq {m} engine active (Gemini failover ready)"
        if gemini_ok:
            m = models.get("gemini_standard", "gemini-2.5-flash")
            return "Gemini", m, "LIVE_AGENT_EXECUTION", f"Live Google Gemini {m} failover engine active"
    else:
        if gemini_ok:
            m = models.get("gemini_standard", "gemini-2.5-flash")
            return "Gemini", m, "LIVE_AGENT_EXECUTION", f"Live Google Gemini {m} engine active (Groq failover ready)"
        if groq_ok:
            m = models.get("groq_standard", "llama-3.3-70b-versatile")
            return "Groq", m, "LIVE_AGENT_EXECUTION", f"Live Groq {m} failover engine active"

    return "LocalEngine", "Deterministic-SDR-v1", "DEMO_FALLBACK_MODE", "External LLM keys offline; local deterministic engine active"


def call_llm(
    prompt: str,
    system_prompt: str = "",
    temperature: float = 0.2,
    json_mode: bool = False,
    tier: str = "standard",
) -> Tuple[str, str, str, str]:
    """
    Universal LLM execution via core.llm_router returning:
    (raw_response_text, provider_name, model_name, execution_mode)
    """
    result = route_llm_call(
        prompt=prompt,
        system_prompt=system_prompt,
        temperature=temperature,
        json_mode=json_mode,
        tier=tier,
    )
    provider_label = _normalize_provider_label(result.provider)
    exec_mode = "DEMO_FALLBACK_MODE" if provider_label == "LocalEngine" else "LIVE_AGENT_EXECUTION"

    telemetry = {
        "provider": provider_label,
        "model": result.model,
        "execution_mode": exec_mode,
        "latency_ms": result.latency_ms,
        "tokens_estimate": result.tokens_estimate,
        "fallback_chain": list(result.fallback_chain),
    }
    with _TELEMETRY_LOCK:
        _LAST_LLM_TELEMETRY.clear()
        _LAST_LLM_TELEMETRY.update(telemetry)
        active_calls = _TELEMETRY_SINK.get()
        if isinstance(active_calls, list):
            active_calls.append(telemetry)

    if provider_label == "LocalEngine":
        fallback_text = json.dumps({
            "status": "LOCAL_SYNTHESIS_SUCCESS",
            "notice": "[DEMO FALLBACK MODE] Generated using local rule-based synthesis engine.",
            "timestamp": time.time(),
        })
        return fallback_text, "LocalEngine", "Deterministic-SDR-v1", "DEMO_FALLBACK_MODE"

    return result.text, provider_label, result.model, exec_mode


def parse_json_safely(raw_text: str) -> Dict[str, Any]:
    """Extracts and parses JSON object from LLM response even if wrapped in markdown code fences."""
    if not raw_text:
        return {}
    
    cleaned = re.sub(r'```(?:json)?\s*', '', raw_text)
    cleaned = re.sub(r'```\s*$', '', cleaned).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r'(\{.*\})', cleaned, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
    return {"raw_response": raw_text}


# ==============================================================================
# 2. OPENAI AGENTS SDK TOOL & FUNCTION_TOOL IMPLEMENTATION
# ==============================================================================

class Tool:
    """Represents an OpenAI Agents SDK Callable Tool with strict input/output contract."""
    def __init__(self, name: str, description: str, func: Callable):
        self.name = name
        self.description = description
        self.func = func
        self.parameters = inspect.signature(func).parameters

    def execute(self, *args, **kwargs) -> Any:
        return self.func(*args, **kwargs)

    def to_openai_schema(self) -> Dict[str, Any]:
        """Converts tool signature to standard OpenAI tool JSON schema."""
        properties = {}
        required = []
        for param_name, param in self.parameters.items():
            param_type = "string"
            if param.annotation == int:
                param_type = "integer"
            elif param.annotation == bool:
                param_type = "boolean"
            elif param.annotation == dict:
                param_type = "object"
            elif param.annotation == list:
                param_type = "array"

            properties[param_name] = {
                "type": param_type,
                "description": f"Argument {param_name}"
            }
            if param.default == inspect.Parameter.empty:
                required.append(param_name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required
                }
            }
        }


def function_tool(func: Callable) -> Tool:
    """Decorator converting a Python function into an OpenAI Agents SDK Tool."""
    name = func.__name__
    desc = func.__doc__ or f"Execute {name}"
    return Tool(name=name, description=desc.strip(), func=func)


# ==============================================================================
# 3. OPENAI AGENTS SDK AGENT & RUNNER CORE
# ==============================================================================

class Agent:
    """
    OpenAI Agents SDK Agent Object.
    Represents an autonomous cognitive worker with instructions, tools, handoffs, and structured schemas.
    """
    def __init__(
        self,
        name: str,
        instructions: str,
        role: str = "Specialist",
        tools: Optional[List[Any]] = None,
        handoffs: Optional[List['Agent']] = None,
        output_type: Optional[Type[BaseModel]] = None,
        model: str = "gpt-4o-mini"
    ):
        self.name = name
        self.instructions = instructions
        self.role = role
        self.tools = tools or []
        self.handoffs = handoffs or []
        self.output_type = output_type
        self.model = model
        self.db = get_db()

    def add_handoff(self, target_agent: 'Agent'):
        self.handoffs.append(target_agent)

    def think_and_generate(
        self,
        prompt: str,
        schema_instruction: str = "",
        tier: str = "standard",
    ) -> Tuple[Dict[str, Any], str, str, str]:
        """
        Executes structured JSON LLM call and returns (parsed_json, provider_name, model_name, execution_mode).
        """
        enhanced_prompt = f"{prompt}\n\nIMPORTANT: Return ONLY a valid JSON object matching this schema. No conversational preamble outside JSON:\n{schema_instruction}"
        raw, provider, model, mode = call_llm(
            enhanced_prompt,
            system_prompt=self.instructions,
            json_mode=True,
            tier=tier,
        )
        parsed = parse_json_safely(raw)
        if self.output_type and parsed:
            try:
                parsed = self.output_type.model_validate(parsed).model_dump()
            except (ValidationError, TypeError, ValueError):
                # Agent-specific normalization supplies safe defaults when a
                # provider returns partial JSON or the deterministic fallback.
                pass
        return parsed, provider, model, mode


class RunContextWrapper:
    """Carries local application state (db connection, active user, session) without polluting prompts."""
    def __init__(self, session_id: str, local_db=None, current_user: str = "Vinay Bhardwaj"):
        self.session_id = session_id
        self.db = local_db or get_db()
        self.current_user = current_user
        self.variables: Dict[str, Any] = {}


class Runner:
    """
    OpenAI Agents SDK Runner.
    Coordinates agent execution loops, tool calling, typed handoffs, memory propagation,
    evaluation/reflection, and observable execution traces (thread-safe + SSE callback).
    """
    def __init__(self, on_event: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.execution_trace: List[Dict[str, Any]] = []
        self.db = get_db()
        self.max_retries = 2
        self._trace_lock = threading.Lock()
        self._on_event = on_event

    def log_trace(self, agent_name: str, step_type: str, details: str, status: str = "SUCCESS", metadata: Optional[Dict] = None):
        """Records an execution event in real-time trace, SSE stream callback, and SQLite audit log."""
        event = {
            "timestamp": time.strftime("%H:%M:%S"),
            "agent": agent_name,
            "type": step_type,
            "status": status,
            "details": details,
            "metadata": metadata or {}
        }
        with self._trace_lock:
            self.execution_trace.append(event)
        if self._on_event:
            try:
                self._on_event(event)
            except Exception:
                pass
        self.db.log_audit(
            agent_name=agent_name,
            action_type=step_type,
            status=status,
            details=details,
            metadata=metadata
        )

    def execute_with_retry(self, tool_func: Callable, args: tuple = (), kwargs: dict = None, max_attempts: int = 2) -> Tuple[Any, str]:
        """
        Executes a tool with bounded retries and failure classification (Transient vs Permanent).
        Follows Course Notebook 5 principles.
        """
        kwargs = kwargs or {}
        attempt = 1
        while attempt <= max_attempts:
            try:
                result = tool_func(*args, **kwargs)
                return result, "SUCCESS"
            except Exception as e:
                attempt += 1
                if attempt > max_attempts:
                    return None, f"FAILED_AFTER_RETRIES: {str(e)}"
                time.sleep(0.3)
        return None, "FAILED"


# Base compatibility class
class BaseAgent(Agent):
    def __init__(self, name: str, role: str, system_prompt: str, tools: Optional[List[Any]] = None):
        super().__init__(name=name, instructions=system_prompt, role=role, tools=tools)

    def log(self, action_type: str, details: str, status: str = "SUCCESS", lead_id: Optional[str] = None, metadata: Optional[Dict] = None):
        self.db.log_audit(agent_name=self.name, action_type=action_type, status=status, details=details, lead_id=lead_id, metadata=metadata)
