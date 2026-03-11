"""app/agents/vector_db.py — TF-IDF vector database for patient record search."""
import math
import pickle
from collections import Counter
from typing import List, Tuple

INDEX_FILE = "medical_index.pkl"


class VectorDB:
    def __init__(self):
        self.chunks     = []
        self.embeddings = []
        self.metadata   = []

    def _tokenize(self, text: str) -> List[str]:
        tokens, word = [], ""
        for ch in text.lower():
            if ch.isalnum():
                word += ch
            else:
                if len(word) > 1:
                    tokens.append(word)
                word = ""
        if len(word) > 1:
            tokens.append(word)
        return tokens

    def _embed(self, text: str) -> dict:
        tokens = self._tokenize(text)
        if not tokens:
            return {}
        tf    = Counter(tokens)
        max_f = max(tf.values())
        return {w: c / max_f for w, c in tf.items()}

    def _cosine(self, v1: dict, v2: dict) -> float:
        common = set(v1) & set(v2)
        if not common:
            return 0.0
        dot  = sum(v1[w] * v2[w] for w in common)
        mag1 = math.sqrt(sum(x ** 2 for x in v1.values()))
        mag2 = math.sqrt(sum(x ** 2 for x in v2.values()))
        return dot / (mag1 * mag2) if mag1 and mag2 else 0.0

    def add(self, text: str, metadata: dict):
        if text.strip():
            self.chunks.append(text.strip())
            self.embeddings.append(self._embed(text))
            self.metadata.append(metadata)

    def search(self, query: str, top_k: int = 5) -> List[Tuple]:
        qv     = self._embed(query)
        scores = [(self._cosine(qv, e), c, m) for c, e, m in zip(self.chunks, self.embeddings, self.metadata)]
        scores.sort(reverse=True)
        return [(c, m, s) for s, c, m in scores[:top_k] if s > 0]

    def save(self, path: str):
        with open(path, "wb") as f:
            pickle.dump({"chunks": self.chunks, "embeddings": self.embeddings, "metadata": self.metadata}, f)

    def load(self, path: str):
        with open(path, "rb") as f:
            d = pickle.load(f)
        self.chunks, self.embeddings, self.metadata = d["chunks"], d["embeddings"], d["metadata"]


vector_db = VectorDB()
