"""Deterministic answer guardrails (Milestone 06).

``find_unsupported_numbers`` checks that every number in a generated answer (amounts, percentages, dates,
counts, codes) is backed by the cited evidence. In business documents a wrong number is the most harmful
kind of hallucination, and checking it needs no extra LLM call.

A number in the answer is supported when one of its readings equals a number in the evidence or the
question. Readings cover Vietnamese and English separators ("1.200.000" / "1,2") and unit words
("58.200 triệu" matches "58.200" in a table measured in millions, and "1,2 tỷ" matches "1.200.000.000").
Sums and differences of two evidence numbers are also accepted, because comparison questions state them
("cao hơn 50.000.000"), but only between decimals or numbers of at least 1000, and only for such results:
small integers must appear literally, otherwise almost any of them would be the difference of two evidence
numbers, and "40.000.001" would pass as 40.000.000 + 1.
"""

import re
from itertools import combinations
from typing import Iterable, List, Optional, Set, Tuple

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# "1. ", "2) ", "- 3. " at the start of a line are list numbering, not claims.
_LIST_MARKER = re.compile(r"^[ \t]*(?:[-*•][ \t]*)?\d{1,2}[.)][ \t]", re.MULTILINE)
_UNIT_WORD = re.compile(r"\s*(nghìn|ngàn|triệu|tỷ|tỉ)\b", re.IGNORECASE)
_MULTIPLIERS = {"nghìn": 1e3, "ngàn": 1e3, "triệu": 1e6, "tỷ": 1e9, "tỉ": 1e9}
_ARITHMETIC_MIN_INTEGER = 1000


def _key(value: float) -> float:
    return round(value, 6)


def _readings(token: str, following_text: str) -> Set[float]:
    """Every value ``token`` may denote, given the text right after it (for unit words)."""
    parts = re.split(r"[.,]", token)
    values: Set[float] = set()
    if len(parts) == 1:
        values.add(float(parts[0]))
    else:
        if all(len(p) == 3 for p in parts[1:]):  # thousands separators: 1.200.000
            values.add(float("".join(parts)))
        values.add(float("".join(parts[:-1]) + "." + parts[-1]))  # decimal: 48.5 / 1,2
    unit = _UNIT_WORD.match(following_text)
    if unit:
        multiplier = _MULTIPLIERS[unit.group(1).lower()]
        values |= {v * multiplier for v in values}
    return {_key(v) for v in values}


def _numbers(text: str) -> List[Tuple[str, Set[float]]]:
    return [(m.group(), _readings(m.group(), text[m.end():m.end() + 12])) for m in _NUMBER.finditer(text)]


def _allows_arithmetic(readings: Iterable[float]) -> bool:
    return any(v != int(v) or v >= _ARITHMETIC_MIN_INTEGER for v in readings)


def find_unsupported_numbers(
    answer: str,
    evidence_texts: Iterable[str],
    question: Optional[str] = None,
) -> List[str]:
    """Numbers in ``answer`` (as written there) that no evidence text or the question supports."""
    supported: Set[float] = set()
    operands: Set[float] = set()  # evidence numbers that may take part in sums and differences
    for text in [*evidence_texts, question or ""]:
        for _, readings in _numbers(text):
            supported |= readings
            operands |= {v for v in readings if _allows_arithmetic([v])}

    computed: Optional[Set[float]] = None
    unsupported: List[str] = []
    for raw, readings in _numbers(_LIST_MARKER.sub(" ", answer)):
        if readings & supported or raw in unsupported:
            continue
        if _allows_arithmetic(readings):
            if computed is None:
                computed = {_key(a + b) for a, b in combinations(operands, 2)}
                computed |= {_key(abs(a - b)) for a, b in combinations(operands, 2)}
            if readings & computed:
                continue
        unsupported.append(raw)
    return unsupported
