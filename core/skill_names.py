from __future__ import annotations

import re
import unicodedata

# Exact equivalences only; related technologies are not interchangeable.
_ALIASES = {
    "postgres": "postgresql",
    "postgres sql": "postgresql",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "k8s": "kubernetes",
    "apache airflow": "airflow",
    "apache spark": "spark",
    "apache kafka": "kafka",
    "pytorch": "pytorch",
    "js": "javascript",
}


def normalize_skill(name: str) -> str:
    key = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
    return _ALIASES.get(key, key)


def contains_skill(text: str, skill: str) -> bool:
    """A lexical mention, never proof of practical experience."""
    key = normalize_skill(skill)
    if not key:
        return False
    variants = {key, skill.casefold(), *(a for a, v in _ALIASES.items() if v == key)}
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return any(
        re.search(r"(?<![\w.+#-])" + re.escape(v) + r"(?![\w.+#-])", normalized)
        for v in variants if v
    )
