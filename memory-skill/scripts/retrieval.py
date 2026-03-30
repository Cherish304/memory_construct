"""
Hybrid retrieval combining vector similarity and BM25 keyword search
Implements MMR diversity ranking and temporal decay
"""

import math
from typing import List, Dict, Any, Optional, Set
from datetime import datetime, timedelta
from collections import defaultdict
import re


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity between two vectors"""
    if len(a) != len(b):
        raise ValueError("Vectors must have same dimension")

    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot / (norm_a * norm_b)


class SearchResult:
    """Represents a single search result"""

    def __init__(self, chunk_id: int, text: str, path: str,
                 start_line: int, end_line: int, score: float = 0.0):
        self.chunk_id = chunk_id
        self.text = text
        self.path = path
        self.start_line = start_line
        self.end_line = end_line
        self.score = score
        self.vector_score: float = 0.0
        self.bm25_score: float = 0.0
        self.ranking: str = "hybrid"  # hybrid, vector, bm25

    @property
    def line_range(self) -> List[int]:
        return [self.start_line, self.end_line]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "path": self.path,
            "lineRange": self.line_range,
            "score": round(self.score, 4),
            "ranking": self.ranking
        }


def extract_date_from_path(path: str) -> Optional[datetime]:
    """Extract date from memory/YYYY-MM-DD.md format

    Args:
        path: File path

    Returns:
        Datetime if path matches daily log format, None otherwise
    """
    match = re.search(r'(\d{4})-(\d{2})-(\d{2})\.md$', path)
    if match:
        year, month, day = map(int, match.groups())
        try:
            return datetime(year, month, day)
        except ValueError:
            return None

    # Also check file mtime as fallback
    return None


def apply_temporal_decay(results: List[SearchResult],
                         half_life_days: float = 30.0) -> List[SearchResult]:
    """Apply temporal decay to search results

    Recent memories are boosted, old memories are penalized.
    Evergreen files (MEMORY.md, non-dated files in memory/) are exempt.

    Args:
        results: Search results to decay
        half_life_days: Half-life in days (default 30)

    Returns:
        Results with adjusted scores
    """
    lambda_param = math.log(2) / half_life_days
    now = datetime.now()

    evergreen_patterns = [
        "MEMORY.md",
        "memory/preferences.md",
        "memory/decisions.md",
        "memory/learnings.md",
        "memory/projects.md",
        "memory/contacts.md"
    ]

    for result in results:
        # Check if this is an evergreen file
        is_evergreen = any(
            result.path.endswith(pattern) or
            (result.path.startswith("memory/") and
             not re.search(r'\d{4}-\d{2}-\d{2}\.md$', result.path))
            for pattern in evergreen_patterns
        )

        if is_evergreen:
            continue  # No decay for evergreen files

        # Extract date from daily log format
        file_date = extract_date_from_path(result.path)
        if not file_date:
            continue  # No date info, no decay

        age_days = (now - file_date).days
        if age_days < 0:
            continue  # Future date, skip

        # Apply exponential decay
        decay_factor = math.exp(-lambda_param * age_days)
        result.score = result.score * decay_factor

    return results


def jaccard_similarity(text1: str, text2: str) -> float:
    """Compute Jaccard similarity between two texts

    Args:
        text1: First text
        text2: Second text

    Returns:
        Jaccard similarity score (0-1)
    """
    # Tokenize by splitting on whitespace and punctuation
    tokens1 = set(re.findall(r'\w+', text1.lower()))
    tokens2 = set(re.findall(r'\w+', text2.lower()))

    if not tokens1 or not tokens2:
        return 0.0

    intersection = tokens1 & tokens2
    union = tokens1 | tokens2

    return len(intersection) / len(union) if union else 0.0


def apply_mmr(results: List[SearchResult],
              lambda_param: float = 0.7) -> List[SearchResult]:
    """Apply Maximal Marginal Relevance (MMR) re-ranking

    Balances relevance with diversity to avoid redundant results.

    Args:
        results: Search results ranked by score
        lambda_param: Balance between relevance (1) and diversity (0)

    Returns:
        Re-ranked results with MMR scores
    """
    if not results or lambda_param >= 1.0:
        return results

    selected: List[SearchResult] = []
    remaining = results.copy()

    # Store original scores as relevance scores
    relevance = {r.chunk_id: r.score for r in results}

    while remaining:
        mmr_scores = []

        for candidate in remaining:
            # Relevance component
            rel_score = relevance[candidate.chunk_id]

            # Diversity penalty: max similarity to selected
            if selected:
                max_sim = max(
                    jaccard_similarity(candidate.text, s.text)
                    for s in selected
                )
                div_penalty = (1 - lambda_param) * max_sim
            else:
                div_penalty = 0

            # MMR score
            mmr_score = lambda_param * rel_score - div_penalty
            mmr_scores.append((candidate, mmr_score))

        # Select candidate with highest MMR score
        best_candidate, _ = max(mmr_scores, key=lambda x: x[1])
        best_candidate.score = max(mm for _, mm in mmr_scores)
        selected.append(best_candidate)
        remaining.remove(best_candidate)

    return selected


def hybrid_search(vector_results: List[Dict[str, Any]],
                  bm25_results: List[Dict[str, Any]],
                  vector_weight: float = 0.7,
                  text_weight: float = 0.3,
                  candidate_multiplier: int = 4) -> List[SearchResult]:
    """Combine vector and BM25 search results with weighted scoring

    Args:
        vector_results: Results from vector search
        bm25_results: Results from BM25 search
        vector_weight: Weight for vector scores (0-1)
        text_weight: Weight for BM25 scores (0-1)
        candidate_multiplier: Multiplier for candidate pool size

    Returns:
        Combined and ranked results
    """
    # Normalize weights
    total_weight = vector_weight + text_weight
    vector_weight = vector_weight / total_weight if total_weight > 0 else 0.5
    text_weight = text_weight / total_weight if total_weight > 0 else 0.5

    # Build result maps by chunk ID
    vector_map: Dict[int, Dict[str, Any]] = {
        r["id"]: r for r in vector_results
    }
    bm25_map: Dict[int, Dict[str, Any]] = {
        r["id"]: r for r in bm25_results
    }

    # Union of all candidate IDs
    all_ids: Set[int] = set(vector_map.keys()) | set(bm25_map.keys())

    # Calculate combined scores
    results: List[SearchResult] = []

    for chunk_id in all_ids:
        vec_data = vector_map.get(chunk_id)
        bm25_data = bm25_map.get(chunk_id)

        # Get scores (use 0 if not present in one ranking)
        vec_score = vec_data["score"] if vec_data else 0.0
        bm25_rank = bm25_data["rank"] if bm25_data else float('inf')

        # Convert BM25 rank to score (lower rank = higher score)
        # Using 1 / (1 + rank) for normalization
        text_score = 1.0 / (1.0 + bm25_rank) if bm25_rank != float('inf') else 0.0

        # Combined score
        combined_score = vector_weight * vec_score + text_weight * text_score

        # Determine source (for citation/debugging)
        if vec_data and bm25_data:
            ranking = "hybrid"
        elif vec_data:
            ranking = "vector"
        else:
            ranking = "bm25"

        # Use best available text data
        data = vec_data or bm25_data

        result = SearchResult(
            chunk_id=chunk_id,
            text=data.get("text", ""),
            path=data.get("path", ""),
            start_line=data.get("start_line", 0),
            end_line=data.get("end_line", 0),
            score=combined_score
        )
        result.vector_score = vec_score
        result.bm25_score = text_score
        result.ranking = ranking

        results.append(result)

    # Sort by combined score descending
    results.sort(key=lambda r: r.score, reverse=True)

    return results


class MemoryRetriever:
    """Main retrieval orchestrator"""

    def __init__(self, storage,
                 vector_weight: float = 0.7,
                 text_weight: float = 0.3,
                 mmr_enabled: bool = False,
                 mmr_lambda: float = 0.7,
                 temporal_decay_enabled: bool = False,
                 half_life_days: float = 30.0):
        """Initialize memory retriever

        Args:
            storage: MemoryStorage instance
            vector_weight: Weight for vector search results
            text_weight: Weight for BM25 search results
            mmr_enabled: Enable MMR diversity re-ranking
            mmr_lambda: MMR lambda parameter
            temporal_decay_enabled: Enable temporal decay
            half_life_days: Temporal decay half-life
        """
        self.storage = storage
        self.vector_weight = vector_weight
        self.text_weight = text_weight
        self.mmr_enabled = mmr_enabled
        self.mmr_lambda = mmr_lambda
        self.temporal_decay_enabled = temporal_decay_enabled
        self.half_life_days = half_life_days

    def search(self, query_embedding: Optional[List[float]],
               query_text: str,
               limit: int = 5) -> List[SearchResult]:
        """Perform hybrid search

        Args:
            query_embedding: Query vector embedding (optional)
            query_text: Query text for BM25
            limit: Maximum results to return

        Returns:
            List of search results
        """
        vector_results: List[Dict[str, Any]] = []
        bm25_results: List[Dict[str, Any]] = []

        # Vector search (if embedding provided)
        if query_embedding:
            vector_results = self._vector_search(query_embedding, limit * 4)

        # BM25 search
        bm25_results = self.storage.bm25_search(query_text, limit * 4)

        # Hybrid merge
        results = hybrid_search(
            vector_results,
            bm25_results,
            self.vector_weight,
            self.text_weight,
            candidate_multiplier=4
        )

        # Apply temporal decay
        if self.temporal_decay_enabled:
            results = apply_temporal_decay(results, self.half_life_days)

        # Re-sort after decay
        results.sort(key=lambda r: r.score, reverse=True)

        # Apply MMR
        if self.mmr_enabled:
            results = apply_mmr(results, self.mmr_lambda)

        # Limit results
        return results[:limit]

    def _vector_search(self, query_embedding: List[float],
                       limit: int) -> List[Dict[str, Any]]:
        """Perform vector similarity search

        Args:
            query_embedding: Query vector
            limit: Max results

        Returns:
            List of {id, score, text, path, start_line, end_line}
        """
        chunks = self.storage.get_all_chunks_with_embeddings()

        results = []
        for chunk in chunks:
            if not chunk["embedding"]:
                continue

            similarity = cosine_similarity(query_embedding, chunk["embedding"])
            results.append({
                "id": chunk["id"],
                "score": similarity,
                "text": chunk["text"],
                "path": chunk["path"],
                "start_line": chunk["start_line"],
                "end_line": chunk["end_line"]
            })

        # Sort by similarity descending
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:limit]
