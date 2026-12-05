"""
Answer generation.
  - claude (default): Claude through the local Claude Code CLI in headless mode (`claude -p`),
    authenticated by the signed-in Claude subscription. Each call is made token-lean: our own short
    system prompt replaces Claude Code's default one, and tools, MCP servers, skills, settings,
    CLAUDE.md files and session saving are all switched off (about 0.6k instead of about 25k input
    tokens per call, measured).
  - fallback: the best retrieved passage, used offline or when a call fails.
"""
import json
import logging
import re
import shutil
import subprocess
import threading
import time
from typing import List, Dict, Tuple, Any, Optional
from app.config import (
    CACHE_DIR, CLAUDE_CLI, CLAUDE_EFFORT, CLAUDE_MODEL, CLAUDE_TIMEOUT_S, LLM_PROVIDER,
)

logger = logging.getLogger("hrassist.llm")
_last = threading.local()   # usage of the most recent call in this thread (read by the pipeline)


def last_call_usage() -> Optional[Dict[str, Any]]:
    """Token usage, latency and model of the last generation call made by this thread."""
    return getattr(_last, "usage", None)


def llm_available() -> bool:
    if LLM_PROVIDER == "claude":
        return shutil.which(CLAUDE_CLI) is not None
    return False


def llm_label() -> str:
    if LLM_PROVIDER == "claude":
        return f"Claude ({CLAUDE_MODEL}, via Claude Code CLI)"
    return "none"

# Fixed marker the model returns when the passages do not answer the question; the pipeline turns it
# into the same hand-off to HR as an out-of-scope retrieval result.
NOT_IN_POLICY = "NOT_IN_POLICY"
HR_CONTACT = "hr@nexora.example, ext. 200"

SYSTEM_INSTRUCTION = (
    "You are HRAssist, the HR assistant of Nexora Technologies. "
    "Answer ONLY using the provided policy context. "
    "The question may use everyday words that differ from the policy's wording; match by meaning, and "
    "answer whenever a passage covers the question, even partly (say which part the policy does not cover). "
    f"Only if no passage is relevant to the question, reply with exactly {NOT_IN_POLICY} and nothing else. "
    "Be concise (max 150 words), friendly, and use bullet points for steps. "
    "Never invent numbers, dates, or policies. Do not give legal advice. "
    "After each statement, cite the passage it comes from as [1], [2], etc., using the passage numbers. "
    "Reply in the language the user wrote in (English, Urdu or Roman Urdu); keep numbers, dates, email "
    "addresses and policy names exactly as they appear in the passages."
)


def build_prompt(
    query: str,
    retrieved_chunks: List[Dict[str, Any]],
    history: List[Tuple[str, str]]
) -> str:
    """Constructs a grounded prompt containing conversation context and retrieved policy passages."""
    prompt_parts = []
    
    # 1. Retrieved Context Passages
    prompt_parts.append("=== OFFICIAL POLICY CONTEXT ===")
    for i, chunk in enumerate(retrieved_chunks, 1):
        prompt_parts.append(
            f"Passage {i} [File: {chunk['source']} | Section: {chunk['heading']}]:\n{chunk['text']}\n"
        )
    
    # 2. Recent Conversation History (last turns)
    if history:
        prompt_parts.append("=== RECENT CONVERSATION HISTORY ===")
        for user_msg, bot_msg in history:
            prompt_parts.append(f"User: {user_msg}\nAssistant: {bot_msg}\n")

    # 3. Current User Question
    prompt_parts.append("=== CURRENT USER QUESTION ===")
    prompt_parts.append(query)
    prompt_parts.append("\nPlease provide a grounded, helpful answer based solely on the policy passages above:")

    return "\n\n".join(prompt_parts)


def generate_offline_fallback(retrieved_chunks: List[Dict[str, Any]]) -> str:
    """Fallback generator when the language model is unavailable or offline."""
    if not retrieved_chunks:
        return "I couldn't find this in the HR policies. Please contact hr@nexora.example or call ext. 200."
    
    top = retrieved_chunks[0]
    if top["source"] == "hr_answers":
        return f"From the HR team:\n\n{top['text']} [1]"
    heading = re.sub(r"^\d+\.\s*", "", top["heading"])
    return f"From the HR policy — {heading}:\n\n{top['text']} [1]"


_EMPTY_MCP = CACHE_DIR / "claude_no_mcp.json"
_CLEAN_CWD = CACHE_DIR / "claude_cwd"   # empty folder: no project CLAUDE.md is discovered


def _call_claude(prompt: str) -> str:
    """
    One headless Claude Code call with everything not needed for a grounded answer switched off.
    The prompt goes in on stdin; JSON output gives the text and the token usage.
    """
    _CLEAN_CWD.mkdir(parents=True, exist_ok=True)
    if not _EMPTY_MCP.exists():
        _EMPTY_MCP.write_text('{"mcpServers": {}}', encoding="utf-8")
    cmd = [CLAUDE_CLI, "-p", "--output-format", "json", "--model", CLAUDE_MODEL, "--effort", CLAUDE_EFFORT,
           "--system-prompt", SYSTEM_INSTRUCTION,
           "--tools", "",                                      # no built-in tools
           "--strict-mcp-config", "--mcp-config", str(_EMPTY_MCP),  # no MCP servers
           "--disable-slash-commands",                         # no skills or commands in context
           "--setting-sources", "",                            # no user/project settings or plugins
           "--no-session-persistence"]                         # nothing written to session history
    started = time.time()
    for attempt in range(3):
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                              timeout=CLAUDE_TIMEOUT_S, cwd=_CLEAN_CWD)
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            data = {"is_error": True, "result": (proc.stderr or proc.stdout)[:300]}
        if not data.get("is_error") and data.get("result"):
            usage = data.get("usage") or {}
            _last.usage = {
                "provider": "claude",
                "model": next(iter(data.get("modelUsage") or {}), CLAUDE_MODEL),
                "input_tokens": (usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
                                 + usage.get("cache_read_input_tokens", 0)),
                "output_tokens": usage.get("output_tokens", 0),
                "cost_usd": data.get("total_cost_usd"),
                "latency_ms": round((time.time() - started) * 1000, 1),
            }
            return str(data["result"]).strip()
        msg = str(data.get("result", ""))
        if any(k in msg.lower() for k in ("rate limit", "overloaded", "429", "529")) and attempt < 2:
            time.sleep(2 ** attempt * 10)
            continue
        raise RuntimeError(f"Claude CLI error: {msg[:200]}")
    return ""


def generate_answer(
    query: str,
    retrieved_chunks: List[Dict[str, Any]],
    history: List[Tuple[str, str]],
    force_offline: bool = False
) -> Tuple[str, bool]:
    """
    Generates a grounded answer with the configured provider (Claude by default).
    Returns (answer, used_llm). Falls back to the top retrieved passage (used_llm=False)
    when offline mode is requested, no provider is available, or the call fails.
    """
    _last.usage = None
    if force_offline or not llm_available():
        logger.info("Using offline policy fallback (no language model available or offline mode requested).")
        return generate_offline_fallback(retrieved_chunks), False

    prompt = build_prompt(query, retrieved_chunks, history)
    try:
        answer = _call_claude(prompt)
        if answer:
            return answer, True
        logger.warning("The language model returned an empty answer, falling back.")
    except Exception as exc:
        logger.error(f"Language model call failed: {exc}. Using fallback.")
    return generate_offline_fallback(retrieved_chunks), False
