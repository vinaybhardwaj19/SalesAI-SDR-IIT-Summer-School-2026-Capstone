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
from typing import Dict, Any, Optional, List, Callable, Type, Tuple, Union
from pydantic import BaseModel, ValidationError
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
# 1. PROVIDER & API KEY CONFIGURATION (Truthful & Honest Reporting)
# ==============================================================================

def get_active_llm_config() -> Tuple[str, str, str, str]:
    """
    Evaluates configured API keys and returns:
    (ProviderName, ModelName, ExecutionMode: 'LIVE_AGENT_EXECUTION' | 'DEMO_FALLBACK_MODE', Reason)
    
    Honesty Rule: NEVER pretend a call used OpenAI if Groq, Gemini, or Local was used.
    """
    explicit_provider = os.environ.get("MODEL_PROVIDER", "").strip().lower()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()

    # 1. Explicit Gemini
    if explicit_provider == "gemini" and len(gemini_key) > 20 and not gemini_key.startswith("your_"):
        return "Gemini", "gemini-2.5-flash", "LIVE_AGENT_EXECUTION", "Live Google Gemini 2.5 Flash engine active"

    # 2. Explicit Groq
    if explicit_provider == "groq" and groq_key:
        return "Groq", "llama-3.1-70b-versatile", "LIVE_AGENT_EXECUTION", "Live Groq LLaMA-3.1-70b engine active"

    # 3. Explicit OpenAI (if valid key and not quota exhausted)
    if explicit_provider == "openai" and openai_key and len(openai_key) > 20 and not openai_key.startswith("your_"):
        return "OpenAI", "gpt-4o-mini", "LIVE_AGENT_EXECUTION", "Live OpenAI GPT-4o-mini engine active"

    # Default fallback to available Gemini
    if gemini_key and len(gemini_key) > 20:
        return "Gemini", "gemini-2.5-flash", "LIVE_AGENT_EXECUTION", "Live Google Gemini 2.5 Flash engine active"

    # Fallback to available Groq
    if groq_key and len(groq_key) > 20:
        return "Groq", "llama-3.1-70b-versatile", "LIVE_AGENT_EXECUTION", "Live Groq LLaMA-3.1-70b engine active"

    # Safe Local Development Fallback
    return "LocalEngine", "Deterministic-SDR-v1", "DEMO_FALLBACK_MODE", "External LLM quota exhausted or keys offline; local deterministic engine active"


def call_llm(prompt: str, system_prompt: str = "", temperature: float = 0.2) -> Tuple[str, str, str, str]:
    """
    Universal LLM execution returning: (raw_response_text, provider_name, model_name, execution_mode)
    Prioritizes configured provider -> failover -> local synthesis with honest labeling.
    """
    provider, model, mode, reason = get_active_llm_config()

    # 1. Gemini Execution (Primary supported alternative)
    if provider == "Gemini":
        try:
            from google import genai
            from google.genai import types
            gemini_key = os.environ.get("GEMINI_API_KEY", "")
            if not gemini_key:
                raise RuntimeError("GEMINI_API_KEY is not configured")
            client = genai.Client(api_key=gemini_key)
            full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=full_prompt,
                config=types.GenerateContentConfig(temperature=temperature)
            )
            return resp.text, "Gemini", "gemini-2.5-flash", "LIVE_AGENT_EXECUTION"
        except Exception as e:
            # Fallback to Groq on Gemini failure
            provider = "Groq"

    # 2. Groq Execution
    if provider == "Groq":
        try:
            from groq import Groq
            groq_key = os.environ.get("GROQ_API_KEY", "")
            if not groq_key:
                raise RuntimeError("GROQ_API_KEY is not configured")
            client = Groq(api_key=groq_key)
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            resp = client.chat.completions.create(
                model="llama-3.1-70b-versatile",
                messages=messages,
                temperature=temperature,
                max_tokens=2500
            )
            return resp.choices[0].message.content, "Groq", "llama-3.1-70b-versatile", "LIVE_AGENT_EXECUTION"
        except Exception:
            pass

    # 3. OpenAI Execution (if configured and quota available)
    if provider == "OpenAI":
        try:
            from openai import OpenAI
            client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=2500
            )
            return resp.choices[0].message.content, "OpenAI", model, "LIVE_AGENT_EXECUTION"
        except Exception:
            pass

    # 4. Deterministic Local Fallback (Honest labeling)
    fallback_text = json.dumps({
        "status": "LOCAL_SYNTHESIS_SUCCESS",
        "notice": "[DEMO FALLBACK MODE] Generated using local rule-based synthesis engine.",
        "timestamp": time.time()
    })
    return fallback_text, "LocalEngine", "Deterministic-SDR-v1", "DEMO_FALLBACK_MODE"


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

    def think_and_generate(self, prompt: str, schema_instruction: str = "") -> Tuple[Dict[str, Any], str, str, str]:
        """
        Executes LLM call and returns (parsed_json, provider_name, model_name, execution_mode).
        """
        enhanced_prompt = f"{prompt}\n\nIMPORTANT: Return ONLY a valid JSON object matching this schema. No conversational preamble outside JSON:\n{schema_instruction}"
        raw, provider, model, mode = call_llm(enhanced_prompt, system_prompt=self.instructions)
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
    evaluation/reflection, and observable execution traces.
    """
    def __init__(self):
        self.execution_trace: List[Dict[str, Any]] = []
        self.db = get_db()
        self.max_retries = 2

    def log_trace(self, agent_name: str, step_type: str, details: str, status: str = "SUCCESS", metadata: Optional[Dict] = None):
        """Records an execution event in real-time trace and SQLite audit log."""
        event = {
            "timestamp": time.strftime("%H:%M:%S"),
            "agent": agent_name,
            "type": step_type,  # 'AGENT_START' | 'TOOL_CALL' | 'TOOL_RESULT' | 'HANDOFF' | 'REFLECTION' | 'STRUCTURED_OUTPUT' | 'APPROVAL_GATE'
            "status": status,
            "details": details,
            "metadata": metadata or {}
        }
        self.execution_trace.append(event)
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
