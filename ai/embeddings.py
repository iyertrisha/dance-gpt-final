import os
from typing import List

from sentence_transformers import SentenceTransformer


class EmbeddingService:
    _instance = None
    _model = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if EmbeddingService._model is None:
            name = os.environ.get("RAG_EMBEDDING_MODEL", "BAAI/bge-m3")
            revision = os.environ.get("RAG_EMBEDDING_REVISION")
            kwargs = {"revision": revision} if revision else {}
            EmbeddingService._model = SentenceTransformer(name, **kwargs)

    @property
    def dimension(self) -> int:
        return self._model.get_sentence_embedding_dimension()

    def embed(self, text: str) -> List[float]:
        return self._model.encode(text, normalize_embeddings=True).tolist()

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return [
            vec.tolist()
            for vec in self._model.encode(texts, normalize_embeddings=True)
        ]
