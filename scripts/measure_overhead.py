"""
Measures the per-call token overhead of a default headless Claude Code call versus HRAssist's lean
call (same short prompt, same model and effort, N calls each). Writes results/claude_overhead.json.
    .venv/bin/python scripts/measure_overhead.py [N]
"""
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import llm                                       # noqa: E402
from app.config import CLAUDE_CLI, CLAUDE_EFFORT, CLAUDE_MODEL, RESULTS_DIR  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
PROMPT = "Reply with the single word OK."
BASE = [CLAUDE_CLI, "-p", "--output-format", "json", "--model", CLAUDE_MODEL, "--effort", CLAUDE_EFFORT,
        "--no-session-persistence"]
LEAN = BASE + ["--system-prompt", llm.SYSTEM_INSTRUCTION, "--tools", "", "--strict-mcp-config",
               "--mcp-config", str(llm._EMPTY_MCP), "--disable-slash-commands", "--setting-sources", ""]


def run(cmd):
    llm._CLEAN_CWD.mkdir(parents=True, exist_ok=True)
    if not llm._EMPTY_MCP.exists():
        llm._EMPTY_MCP.write_text('{"mcpServers": {}}', encoding="utf-8")
    t = time.time()
    out = subprocess.run(cmd, input=PROMPT, capture_output=True, text=True, timeout=180, cwd=llm._CLEAN_CWD)
    d = json.loads(out.stdout)
    u = d.get("usage") or {}
    return {"input_tokens": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
            + u.get("cache_read_input_tokens", 0),
            "output_tokens": u.get("output_tokens", 0), "latency_ms": (time.time() - t) * 1000,
            "model": next(iter(d.get("modelUsage") or {}), CLAUDE_MODEL)}


result = {"prompt": PROMPT, "n": N, "model_alias": CLAUDE_MODEL, "effort": CLAUDE_EFFORT}
for name, cmd in (("default", BASE), ("lean", LEAN)):
    runs = [run(cmd) for _ in range(N)]
    result[name] = {"runs": runs,
                    "median_input_tokens": statistics.median(r["input_tokens"] for r in runs),
                    "median_latency_ms": statistics.median(r["latency_ms"] for r in runs),
                    "model": runs[0]["model"]}
result["input_reduction_factor"] = result["default"]["median_input_tokens"] / result["lean"]["median_input_tokens"]
RESULTS_DIR.mkdir(exist_ok=True)
(RESULTS_DIR / "claude_overhead.json").write_text(json.dumps(result, indent=2))
print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk != "runs"})
                  for k, v in result.items()}, indent=2))
