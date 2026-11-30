"""Developer Mode code snippet loader and non-repeating shuffle service."""

import json
import random
from functools import lru_cache

from app.config import ALLOWED_DEV_LANGUAGES, DEV_DATA_DIR


@lru_cache(maxsize=16)
def load_dev_snippets(language: str) -> tuple[str, ...]:
    """Load and cache code snippets for a validated developer language."""
    if language not in ALLOWED_DEV_LANGUAGES:
        raise ValueError(f"Unsupported developer language: {language}")
    path = DEV_DATA_DIR / f"{language}.json"
    with path.open("r", encoding="utf-8") as handle:
        snippets = json.load(handle)
    if not isinstance(snippets, list) or not snippets:
        raise ValueError(f"Snippet list for '{language}' is empty or invalid.")
    return tuple(str(s) for s in snippets)


def get_shuffled_snippets(language: str, count: int = 15) -> list[str]:
    """Return `count` shuffled code snippets without consecutive repeats."""
    pool = list(load_dev_snippets(language))
    result: list[str] = []
    prev: str | None = None

    while len(result) < count:
        chunk = pool.copy()
        random.shuffle(chunk)
        for idx, snippet in enumerate(chunk):
            if snippet == prev:
                swap_idx = next(
                    (j for j in range(idx + 1, len(chunk)) if chunk[j] != prev),
                    None,
                )
                if swap_idx is not None:
                    chunk[idx], chunk[swap_idx] = chunk[swap_idx], chunk[idx]
                    snippet = chunk[idx]
                else:
                    continue
            result.append(snippet)
            prev = snippet
            if len(result) >= count:
                break

    return result
