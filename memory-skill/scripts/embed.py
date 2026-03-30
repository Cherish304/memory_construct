"""
Embedding provider abstraction
Supports multiple embedding providers: OpenAI, Gemini, Ollama, local
"""

import os
import math
from abc import ABC, abstractmethod
from typing import List, Optional
from dataclasses import dataclass


@dataclass
class EmbeddingResult:
    """Result from embedding generation"""
    embedding: List[float]
    model: str
    provider: str
    dimension: int


class EmbeddingProvider(ABC):
    """Base class for embedding providers"""

    @abstractmethod
    def embed(self, text: str) -> EmbeddingResult:
        """Generate embedding for a single text"""
        pass

    @abstractmethod
    def embed_batch(self, texts: List[str]) -> List[EmbeddingResult]:
        """Generate embeddings for multiple texts"""
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Get embedding dimension"""
        pass


class OpenAIEmbedding(EmbeddingProvider):
    """OpenAI embedding provider"""

    def __init__(self, api_key: Optional[str] = None,
                 model: str = "text-embedding-3-small",
                 base_url: Optional[str] = None):
        """Initialize OpenAI embedding provider

        Args:
            api_key: OpenAI API key (defaults to OPENAI_API_KEY env var)
            model: Model name (default: text-embedding-3-small)
            base_url: Custom base URL for OpenAI-compatible endpoints
        """
        try:
            import openai
            self.openai = openai
        except ImportError:
            raise ImportError(
                "OpenAI package not installed. "
                "Install with: pip install openai"
            )

        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OpenAI API key required")

        self.model = model
        self.base_url = base_url

        # Model dimensions
        self._dimensions = {
            "text-embedding-3-small": 1536,
            "text-embedding-3-large": 3072,
            "text-embedding-ada-002": 1536,
        }

    @property
    def dimension(self) -> int:
        return self._dimensions.get(self.model, 1536)

    def embed(self, text: str) -> EmbeddingResult:
        client = self.openai.OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )

        response = client.embeddings.create(
            model=self.model,
            input=text
        )

        return EmbeddingResult(
            embedding=response.data[0].embedding,
            model=self.model,
            provider="openai",
            dimension=self.dimension
        )

    def embed_batch(self, texts: List[str]) -> List[EmbeddingResult]:
        client = self.openai.OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )

        response = client.embeddings.create(
            model=self.model,
            input=texts
        )

        return [
            EmbeddingResult(
                embedding=item.embedding,
                model=self.model,
                provider="openai",
                dimension=self.dimension
            )
            for item in response.data
        ]


class GeminiEmbedding(EmbeddingProvider):
    """Google Gemini embedding provider"""

    def __init__(self, api_key: Optional[str] = None,
                 model: str = "text-embedding-001"):
        """Initialize Gemini embedding provider

        Args:
            api_key: Gemini API key (defaults to GEMINI_API_KEY env var)
            model: Model name
        """
        try:
            import google.generativeai as genai
            self.genai = genai
        except ImportError:
            raise ImportError(
                "Google Generative AI package not installed. "
                "Install with: pip install google-generativeai"
            )

        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("Gemini API key required")

        self.genai.configure(api_key=self.api_key)
        self.model = model

        self._dimensions = {
            "text-embedding-001": 768,
            "gemini-embedding-001": 768,
        }

    @property
    def dimension(self) -> int:
        return self._dimensions.get(self.model, 768)

    def embed(self, text: str) -> EmbeddingResult:
        result = self.genai.embed_content(
            model=f"models/{self.model}",
            content=text,
            task_type="retrieval_document"
        )

        return EmbeddingResult(
            embedding=result["embedding"],
            model=self.model,
            provider="gemini",
            dimension=self.dimension
        )

    def embed_batch(self, texts: List[str]) -> List[EmbeddingResult]:
        # Gemini doesn't have batch endpoint, embed sequentially
        return [self.embed(text) for text in texts]


class OllamaEmbedding(EmbeddingProvider):
    """Ollama local embedding provider"""

    def __init__(self, base_url: str = "http://localhost:11434",
                 model: str = "nomic-embed-text"):
        """Initialize Ollama embedding provider

        Args:
            base_url: Ollama API base URL
            model: Model name
        """
        try:
            import requests
            self.requests = requests
        except ImportError:
            raise ImportError(
                "Requests package not installed. "
                "Install with: pip install requests"
            )

        self.base_url = base_url.rstrip("/")
        self.model = model

    @property
    def dimension(self) -> int:
        # Get actual dimension from model
        try:
            response = self.requests.get(f"{self.base_url}/api/show")
            data = response.json()
            # Varies by model, typically 768 or 1536
            return data.get("embedding_dimension", 768)
        except:
            return 768

    def embed(self, text: str) -> EmbeddingResult:
        response = self.requests.post(
            f"{self.base_url}/api/embeddings",
            json={"model": self.model, "prompt": text}
        )
        response.raise_for_status()

        data = response.json()
        embedding = data.get("embedding", [])

        return EmbeddingResult(
            embedding=embedding,
            model=self.model,
            provider="ollama",
            dimension=len(embedding)
        )

    def embed_batch(self, texts: List[str]) -> List[EmbeddingResult]:
        return [self.embed(text) for text in texts]


class MockEmbedding(EmbeddingProvider):
    """Mock embedding provider for testing (uses hash-based pseudo-vectors)"""

    def __init__(self, dimension: int = 1536):
        """Initialize mock embedding provider

        Args:
            dimension: Embedding vector dimension
        """
        self._dim = dimension

    @property
    def dimension(self) -> int:
        return self._dim

    def embed(self, text: str) -> EmbeddingResult:
        """Generate deterministic pseudo-embedding from text hash"""
        import hashlib

        # Create deterministic but unique vectors from text
        hash_obj = hashlib.sha256(text.encode())
        hash_bytes = hash_obj.digest()

        # Expand hash to desired dimension
        embedding = []
        for i in range(self._dim):
            byte_val = hash_bytes[i % len(hash_bytes)]
            # Normalize to [-1, 1]
            embedding.append((byte_val - 128) / 128.0)

        # L2 normalize
        norm = math.sqrt(sum(x * x for x in embedding))
        embedding = [x / norm for x in embedding]

        return EmbeddingResult(
            embedding=embedding,
            model="mock",
            provider="mock",
            dimension=self._dim
        )

    def embed_batch(self, texts: List[str]) -> List[EmbeddingResult]:
        return [self.embed(text) for text in texts]


def get_provider(provider: str = "auto",
                 api_key: Optional[str] = None,
                 model: Optional[str] = None,
                 fallback: Optional[str] = None) -> EmbeddingProvider:
    """Get embedding provider instance

    Args:
        provider: Provider name (auto, openai, gemini, ollama, local, mock)
        api_key: API key (optional, auto-detected from env)
        model: Model name (optional, uses provider default)
        fallback: Fallback provider if primary fails

    Returns:
        EmbeddingProvider instance
    """
    if provider == "auto":
        # Auto-detect based on available API keys
        if os.getenv("OPENAI_API_KEY"):
            provider = "openai"
        elif os.getenv("GEMINI_API_KEY"):
            provider = "gemini"
        else:
            provider = "mock"

    providers = {
        "openai": lambda: OpenAIEmbedding(api_key=api_key, model=model or "text-embedding-3-small"),
        "gemini": lambda: GeminiEmbedding(api_key=api_key, model=model or "text-embedding-001"),
        "ollama": lambda: OllamaEmbedding(model=model or "nomic-embed-text"),
        "mock": lambda: MockEmbedding(),
    }

    if provider not in providers:
        raise ValueError(f"Unknown provider: {provider}")

    try:
        return providers[provider]()
    except Exception as e:
        if fallback:
            return get_provider(fallback, api_key=api_key, model=model)
        raise
