"""
Configuration settings for HRAssist application.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env
load_dotenv(BASE_DIR / ".env")

# Answer generation. "claude" calls the local Claude Code CLI in headless mode (`claude -p`), which
# uses the signed-in Claude subscription; no API key is stored by this app. "none" always uses the
# offline fallback.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "claude").strip().lower()
CLAUDE_CLI = os.getenv("CLAUDE_CLI", "claude").strip()
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "sonnet").strip()
# HRASSIST_ prefix on purpose: a Claude Code session exports its own CLAUDE_EFFORT, which silently
# overrode this setting in every run launched from such a session.
CLAUDE_EFFORT = os.getenv("HRASSIST_CLAUDE_EFFORT", "medium").strip()
CLAUDE_TIMEOUT_S = int(os.getenv("CLAUDE_TIMEOUT_S", "150"))

# RAG & Retriever configuration
TOP_K = int(os.getenv("TOP_K", "4"))
MIN_SCORE = float(os.getenv("MIN_SCORE", "0.08"))
# Retrieval mode: "tfidf" (baseline), "bm25", or "hybrid" (TF-IDF + BM25 + dense embeddings, fused by RRF)
RETRIEVER_MODE = os.getenv("RETRIEVER_MODE", "hybrid").strip().lower()
# Embeddings for semantic retrieval: "local" runs a small ONNX model on the CPU (fastembed),
# "none" disables the semantic ranking.
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "local").strip().lower()
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5").strip()
# Minimum embedding cosine similarity for in-scope. 0.55 = midpoint between the highest out-of-scope
# (0.478) and lowest in-scope (0.627) score on the STANDARD set with bge-small-en-v1.5 (evaluate.py --compare)
MIN_SEMANTIC_SCORE = float(os.getenv("MIN_SEMANTIC_SCORE", "0.55"))
# Optional offline scope check: share of the question's distinctive (IDF-weighted) words found in the
# top passages. OFF by default (0): at 0.30 (chosen on the standard set) it caught 2/5 more
# out-of-scope paraphrases but raised false escalation on the held-out paraphrase set from 23.3% to
# 36.7% (pilot). Kept for the ablation.
MIN_COVERAGE = float(os.getenv("MIN_COVERAGE", "0"))
# Answers HR writes in the console become part of the knowledge base. evaluate.py turns this off
# so benchmark results depend only on the fixed policy documents.
INCLUDE_HR_ANSWERS = os.getenv("INCLUDE_HR_ANSWERS", "1") == "1"

# Server configuration
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

# Paths
KNOWLEDGE_BASE_DIR = BASE_DIR / "knowledge_base"
STATIC_DIR = BASE_DIR / "static"
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "hrassist.db")))
CACHE_DIR = BASE_DIR / ".cache"
EVALUATION_DIR = BASE_DIR / "evaluation"
RESULTS_DIR = BASE_DIR / "results"
