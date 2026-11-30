"""Typing metrics calculation helpers (mirrored on client-side JS)."""

import math
from collections.abc import Sequence


def calculate_wpm(correct_chars: int, elapsed_seconds: float) -> float:
    """Compute net WPM: (correct characters / 5) / minutes."""
    if elapsed_seconds <= 0 or correct_chars <= 0:
        return 0.0
    minutes = elapsed_seconds / 60.0
    return round((correct_chars / 5.0) / minutes, 2)


def calculate_raw_wpm(total_typed_chars: int, elapsed_seconds: float) -> float:
    """Compute raw WPM: (all typed characters / 5) / minutes."""
    if elapsed_seconds <= 0 or total_typed_chars <= 0:
        return 0.0
    minutes = elapsed_seconds / 60.0
    return round((total_typed_chars / 5.0) / minutes, 2)


def calculate_accuracy(correct_keystrokes: int, total_keystrokes: int) -> float:
    """Compute accuracy percentage: (correct keystrokes / total keystrokes) * 100."""
    if total_keystrokes <= 0:
        return 100.0
    ratio = max(0.0, min(1.0, correct_keystrokes / total_keystrokes))
    return round(ratio * 100.0, 2)


def calculate_consistency(wpm_samples: Sequence[float]) -> float:
    """
    Compute consistency percentage based on the coefficient of variation (CV)
    of per-interval WPM samples across the test.
    """
    valid = [float(x) for x in wpm_samples if x >= 0]
    if len(valid) < 2:
        return 100.0 if valid else 0.0
    mean = sum(valid) / len(valid)
    if mean <= 0:
        return 0.0
    variance = sum((x - mean) ** 2 for x in valid) / len(valid)
    std_dev = math.sqrt(variance)
    cv = (std_dev / mean) * 100.0
    return round(max(0.0, min(100.0, 100.0 - cv)), 2)
