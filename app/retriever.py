"""
Hybrid retriever for HRAssist.
Loads markdown policy documents from knowledge_base/, chunks them (~120 words on headings/paragraphs)
and ranks chunks with three signals:
  - TF-IDF cosine similarity (the baseline; also used for the out-of-scope check)
  - Okapi BM25 (a stronger keyword ranking function)
  - dense embeddings (BAAI/bge-small-en-v1.5, local; semantic similarity, handles paraphrased questions)
In "hybrid" mode the three rankings are combined with Reciprocal Rank Fusion (RRF).
"""
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Dict, Any, Optional

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import (
    INCLUDE_HR_ANSWERS, KNOWLEDGE_BASE_DIR, MIN_COVERAGE, MIN_SCORE, MIN_SEMANTIC_SCORE,
    RETRIEVER_MODE, TOP_K
)
from app.embeddings import embed_texts, embeddings_available

RRF_K = 60  # standard constant from Cormack et al. (2009)
RETRY_DENSE_AFTER_S = 60


_TOKEN_RE = re.compile(r"[a-z0-9@.:\-]*[a-z0-9]")


def normalize_token(token: str) -> str:
    """Light plural folding so "stages"/"stage" and "policies"/"policy" match."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def tokenize(text: str) -> List[str]:
    """
    Lowercase, keep emails/times like hr@nexora.example and 9:00, drop stop words, fold plurals.
    Hyphenated words are indexed whole and by part, so "harassment" matches "anti-harassment".
    """
    tokens = []
    for t in _TOKEN_RE.findall(text.lower()):
        parts = [t]
        if "-" in t and "@" not in t:
            parts += [p for p in t.split("-") if p]
        tokens += [normalize_token(p) for p in parts if p not in ENGLISH_STOP_WORDS]
    return tokens


@dataclass
class RetrievalResult:
    """Ranked chunks plus the signals used to decide whether a question is in scope."""
    chunks: List[Dict[str, Any]]
    best_lexical: float
    best_semantic: Optional[float]
    in_scope: bool
    coverage: Optional[float] = None


class BM25:
    """Minimal Okapi BM25 over a fixed corpus (k1=1.5, b=0.75)."""

    def __init__(self, corpus: List[str], k1: float = 1.5, b: float = 0.75):
        self.vectorizer = CountVectorizer(tokenizer=tokenize, lowercase=False, token_pattern=None)
        tf = self.vectorizer.fit_transform(corpus).toarray().astype(np.float32)
        n_docs = tf.shape[0]
        df = (tf > 0).sum(axis=0)
        self.idf = np.log(1 + (n_docs - df + 0.5) / (df + 0.5))
        doc_len = tf.sum(axis=1, keepdims=True)
        norm = k1 * (1 - b + b * doc_len / max(doc_len.mean(), 1e-9))
        # Pre-compute the per-(doc, term) BM25 weight; a query score is then a sum over its terms.
        self.weights = tf * (k1 + 1) / (tf + norm)

    def scores(self, query: str) -> np.ndarray:
        q = (self.vectorizer.transform([query]).toarray()[0] > 0)
        return (self.weights[:, q] * self.idf[q]).sum(axis=1)


class PolicyChunk:
    def __init__(self, text: str, source: str, heading: str, doc_title: str = ""):
        self.text = text
        self.source = source
        self.heading = heading
        # Text used for indexing: the document title and section heading give each chunk context,
        # e.g. a chunk under "3. The 3-Stage Interview Process" is findable by "interview".
        self.doc_title = doc_title.split("—")[-1].strip() if doc_title else source
        self.index_text = f"{doc_title}. {heading}. {text}"

    def to_dict(self, score: float = 0.0) -> Dict[str, Any]:
        return {
            "text": self.text,
            "source": self.source,
            "heading": self.heading,
            "doc_title": self.doc_title,
            "score": round(float(score), 4)
        }


class PolicyRetriever:
    def __init__(self, kb_dir: Optional[Path] = None):
        self.kb_dir = kb_dir or KNOWLEDGE_BASE_DIR
        self.chunks: List[PolicyChunk] = []
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.tfidf_matrix = None
        self.bm25: Optional[BM25] = None
        self.doc_embeddings: Optional[np.ndarray] = None
        self._dense_tried_at = 0.0
        self.load_and_index()

    def _split_into_chunks(self, content: str, filename: str) -> List[PolicyChunk]:
        """Splits markdown content into ~120 word chunks based on headings and paragraphs."""
        chunks: List[PolicyChunk] = []
        lines = content.splitlines()
        
        current_heading = "General Policy"
        doc_title = ""
        current_buffer = []

        for line in lines:
            stripped = line.strip()
            # Skip academic disclaimer line
            if "Sample policy for academic demonstration" in stripped:
                continue

            # Heading detection
            heading_match = re.match(r"^#{1,4}\s+(.+)$", stripped)
            if heading_match:
                # Flush existing buffer if present
                if current_buffer:
                    buffer_text = "\n".join(current_buffer).strip()
                    if buffer_text:
                        chunks.extend(self._sub_chunk(buffer_text, filename, current_heading, doc_title))
                    current_buffer = []
                current_heading = heading_match.group(1).strip()
                if stripped.startswith("# ") and not doc_title:
                    doc_title = current_heading
            else:
                if stripped:
                    current_buffer.append(stripped)

        # Flush final buffer
        if current_buffer:
            buffer_text = "\n".join(current_buffer).strip()
            if buffer_text:
                chunks.extend(self._sub_chunk(buffer_text, filename, current_heading, doc_title))

        return chunks

    def _sub_chunk(
        self, text: str, filename: str, heading: str, doc_title: str = "", target_words: int = 120
    ) -> List[PolicyChunk]:
        """Splits longer text blocks into target word-length chunks without breaking abruptly."""
        paragraphs = [p for p in text.split("\n") if p.split()]
        sub_chunks: List[PolicyChunk] = []
        current: List[str] = []  # paragraphs (lines) kept intact so bullet lists survive
        count = 0

        for p in paragraphs:
            n = len(p.split())
            if count + n > target_words and count >= 40:
                sub_chunks.append(PolicyChunk("\n".join(current), filename, heading, doc_title))
                current, count = [p], n
            else:
                current.append(p)
                count += n

        if current:
            sub_chunks.append(PolicyChunk("\n".join(current), filename, heading, doc_title))

        return sub_chunks

    def load_and_index(self):
        """Loads all .md files in the knowledge base and builds the TF-IDF matrix."""
        self.chunks = []
        md_files = list(self.kb_dir.glob("*.md"))
        
        for file_path in md_files:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            chunks = self._split_into_chunks(content, file_path.name)
            self.chunks.extend(chunks)

        if INCLUDE_HR_ANSWERS:
            from app.hr import list_kb_entries  # imported here: hr -> database -> retriever order
            for entry in list_kb_entries():
                self.chunks.append(PolicyChunk(entry["answer"], "hr_answers", entry["question"],
                                               "Nexora Technologies — Answers from HR"))

        if not self.chunks:
            # Fallback empty chunk to prevent errors
            self.chunks.append(PolicyChunk("No policy available", "none", "none"))

        corpus = [chunk.index_text for chunk in self.chunks]
        self.vectorizer = TfidfVectorizer(
            tokenizer=tokenize,
            token_pattern=None,
            lowercase=False,
            ngram_range=(1, 2),
        )
        self.tfidf_matrix = self.vectorizer.fit_transform(corpus)
        self.bm25 = BM25(corpus)
        # "baseline" = the original design (raw chunk text, no headings, no plural folding),
        # kept only so the evaluation can measure how much the improvements help.
        self.baseline_vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self.baseline_matrix = self.baseline_vectorizer.fit_transform([c.text for c in self.chunks])
        self.doc_embeddings = None
        self._dense_tried_at = 0.0

    def _ensure_dense(self) -> bool:
        """Embeds all chunks once (cached on disk). Retries at most once a minute after a failure."""
        if self.doc_embeddings is not None:
            return True
        if not embeddings_available() or time.time() - self._dense_tried_at < RETRY_DENSE_AFTER_S:
            return False
        self._dense_tried_at = time.time()
        self.doc_embeddings = embed_texts([c.index_text for c in self.chunks], "RETRIEVAL_DOCUMENT")
        return self.doc_embeddings is not None

    def retrieve(self, query: str, k: int = TOP_K, mode: Optional[str] = None) -> RetrievalResult:
        """
        Ranks chunks for a query.
        mode: "baseline", "tfidf", "bm25", "dense", "dense_lex" or "hybrid" (defaults to RETRIEVER_MODE).
        "dense_lex" is dense ranking plus BM25's best passage when dense missed it (k + 1 passages at most).
        "dense" ranks by embedding similarity alone and falls back to hybrid fusion of the lexical
        rankings when embeddings are unavailable.
        Scope check: when embeddings are available the question is in scope if its best semantic
        similarity >= MIN_SEMANTIC_SCORE (meaning-based, so generic words such as "office" or
        "employees" do not make an unrelated question look relevant). Without embeddings it falls
        back to best TF-IDF similarity >= MIN_SCORE.
        """
        mode = mode or RETRIEVER_MODE
        if mode == "baseline":
            lexical = cosine_similarity(
                self.baseline_vectorizer.transform([query]), self.baseline_matrix
            ).flatten()
        else:
            lexical = cosine_similarity(self.vectorizer.transform([query]), self.tfidf_matrix).flatten()

        semantic = None
        if mode in ("hybrid", "dense", "dense_lex") and self._ensure_dense():
            q_vec = embed_texts([query], "RETRIEVAL_QUERY")
            if q_vec is not None:
                semantic = self.doc_embeddings @ q_vec[0]

        if mode in ("tfidf", "baseline"):
            ranking = lexical
        elif mode == "bm25":
            ranking = self.bm25.scores(query)
        elif mode in ("dense", "dense_lex") and semantic is not None:
            ranking = semantic
        else:
            rankings = [lexical, self.bm25.scores(query)]
            if semantic is not None:
                rankings.append(semantic)
            ranking = np.zeros(len(self.chunks))
            for scores in rankings:
                ranks = np.empty(len(scores), dtype=int)
                ranks[np.argsort(-scores)] = np.arange(1, len(scores) + 1)
                ranking += 1.0 / (RRF_K + ranks)

        top = np.argsort(-ranking)[:k]
        if mode == "dense_lex" and semantic is not None:
            # Lexical rescue: dense ranking keeps its top k untouched; if BM25's best passage (an exact
            # rare term such as "freelance") is missing, it is added as one extra passage. Unlike RRF,
            # lexical matches can add recall but never displace a dense result.
            bm = self.bm25.scores(query)
            best = int(np.argmax(bm))
            if bm[best] > 0 and best not in top:
                top = np.append(top, best)
        chunks = []
        for idx in top:
            item = self.chunks[idx].to_dict(score=lexical[idx])
            if semantic is not None:
                item["semantic_score"] = round(float(semantic[idx]), 4)
            chunks.append(item)

        best_lexical = float(lexical.max())
        best_semantic = float(semantic.max()) if semantic is not None else None
        coverage = None
        if best_semantic is not None:
            in_scope = best_semantic >= MIN_SEMANTIC_SCORE
        elif mode == "baseline":
            in_scope = best_lexical >= MIN_SCORE  # the original rule, kept for comparison
        else:
            coverage = self.query_coverage(query, [self.chunks[i] for i in top[:3]])
            in_scope = best_lexical >= MIN_SCORE and (MIN_COVERAGE <= 0 or coverage >= MIN_COVERAGE)
        return RetrievalResult(chunks, best_lexical, best_semantic, in_scope, coverage)

    def query_coverage(self, query: str, passages: List["PolicyChunk"]) -> float:
        """
        IDF-weighted share of the query's words that occur in the passages. A word the corpus never
        uses counts as maximally distinctive, so "Can I bring my dog to the office?" scores low even
        though "office" matches.
        """
        vocab, idf = self.vectorizer.vocabulary_, self.vectorizer.idf_
        words = [t for t in dict.fromkeys(tokenize(query)) if not t.isdigit()]
        if not words:
            return 0.0
        present = set(tokenize(" ".join(f"{c.heading} {c.text}" for c in passages)))
        weight = lambda t: idf[vocab[t]] if t in vocab else idf.max()
        total = sum(weight(t) for t in words)
        return float(sum(weight(t) for t in words if t in present) / total)

    def search(self, query: str, k: int = TOP_K, mode: Optional[str] = None) -> List[Dict[str, Any]]:
        """Returns the top-k chunks as {text, source, heading, score} (score = TF-IDF similarity)."""
        return self.retrieve(query, k, mode).chunks


# Global singleton instance
_retriever_instance: Optional[PolicyRetriever] = None


def get_retriever() -> PolicyRetriever:
    global _retriever_instance
    if _retriever_instance is None:
        _retriever_instance = PolicyRetriever()
    return _retriever_instance


def reload_retriever() -> PolicyRetriever:
    """Rebuilds the index, e.g. after HR adds an answer (embeddings come from the disk cache)."""
    global _retriever_instance
    _retriever_instance = PolicyRetriever()
    return _retriever_instance
