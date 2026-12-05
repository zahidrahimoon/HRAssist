"""
Test setup: runs before any app module is imported.
- Uses a throw-away SQLite file so tests never pollute the real hrassist.db (and the dashboard).
- Switches off the language model and embeddings so tests never call the network (python-dotenv
  does not override variables that are already set).
"""
import os
import tempfile

os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test_hrassist.db")
# Tests never call a language model (Claude CLI) and use lexical retrieval only, so they
# are fast, free and deterministic. The model-dependent behaviour is mocked where it is tested.
os.environ["LLM_PROVIDER"] = "none"
os.environ["EMBEDDING_PROVIDER"] = "none"
os.environ["DEMO_ACTIVITY"] = "0"   # tests start from the study personas' records only
