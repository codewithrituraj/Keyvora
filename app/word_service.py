"""Word list loader and non-repeating shuffle service."""

import json
import random
from functools import lru_cache

from app.config import ALLOWED_LEVELS, DATA_DIR


@lru_cache(maxsize=4)
def load_word_list(level: str) -> tuple[str, ...]:
    """Load and cache the word list for a validated level."""
    if level not in ALLOWED_LEVELS:
        raise ValueError(f"Invalid level: {level}")
    path = DATA_DIR / f"{level}.json"
    with path.open("r", encoding="utf-8") as handle:
        words = json.load(handle)
    if not isinstance(words, list) or not words:
        raise ValueError(f"Word list for '{level}' is empty or invalid.")
    return tuple(str(w) for w in words)


def get_shuffled_words(level: str, count: int = 120) -> list[str]:
    """
    Return `count` shuffled words for `level`, guaranteeing no two consecutive
    words are identical.
    """
    pool = list(load_word_list(level))
    result: list[str] = []
    prev_word: str | None = None

    while len(result) < count:
        chunk = pool.copy()
        random.shuffle(chunk)
        for idx, word in enumerate(chunk):
            if word == prev_word:
                # Swap with the next different word in the chunk if available
                swap_idx = next(
                    (j for j in range(idx + 1, len(chunk)) if chunk[j] != prev_word),
                    None,
                )
                if swap_idx is not None:
                    chunk[idx], chunk[swap_idx] = chunk[swap_idx], chunk[idx]
                    word = chunk[idx]
                else:
                    continue
            result.append(word)
            prev_word = word
            if len(result) >= count:
                break

    return result
