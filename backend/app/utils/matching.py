"""Text-based matching between lost and found items (port of src/matching.ts)."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "this", "that", "these", "those", "it", "its", "i", "you", "he", "she",
    "we", "they", "my", "your", "his", "her", "our", "their",
    "ko", "mo", "ni", "si", "ang", "ng", "sa", "na", "ay", "mga", "yung", "ung",
}

WEIGHTS = {"category": 30, "location": 20, "name": 25, "description": 15, "date": 10}

_NON_ALNUM = re.compile(r"[^a-z0-9\s]")


def js_round(x: float) -> int:
    """JavaScript Math.round for non-negative numbers (round half up)."""
    return int(math.floor(x + 0.5))


def tokenize(text: Optional[str]) -> list[str]:
    if not text:
        return []
    cleaned = _NON_ALNUM.sub(" ", text.lower())
    return [w for w in cleaned.split() if len(w) > 2 and w not in STOP_WORDS]


def cosine_similarity(a: Optional[str], b: Optional[str]) -> float:
    ta, tb = tokenize(a), tokenize(b)
    if not ta or not tb:
        return 0.0
    fa, fb = Counter(ta), Counter(tb)
    dot = sum(fa[t] * fb[t] for t in fa.keys() & fb.keys())
    mag_a = math.sqrt(sum(v * v for v in fa.values()))
    mag_b = math.sqrt(sum(v * v for v in fb.values()))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def jaccard_similarity(a: Optional[str], b: Optional[str]) -> float:
    sa, sb = set(tokenize(a)), set(tokenize(b))
    if not sa and not sb:
        return 0.0
    union = sa | sb
    if not union:
        return 0.0
    return len(sa & sb) / len(union)


def levenshtein_similarity(a: Optional[str], b: Optional[str]) -> float:
    s1 = (a or "").lower().strip()
    s2 = (b or "").lower().strip()
    if s1 == s2:
        return 1.0
    if not s1 or not s2:
        return 0.0
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1, start=1):
        cur = [i] + [0] * len(s2)
        for j, c2 in enumerate(s2, start=1):
            cost = 0 if c1 == c2 else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return 1 - prev[len(s2)] / max(len(s1), len(s2))


def date_proximity_score(a: Optional[datetime], b: Optional[datetime]) -> float:
    if a is None or b is None:
        return 0.0
    diff_days = abs((a - b).total_seconds()) / 86400
    if diff_days <= 1:
        return 1.0
    if diff_days <= 3:
        return 0.8
    if diff_days <= 7:
        return 0.6
    if diff_days <= 14:
        return 0.4
    if diff_days <= 30:
        return 0.2
    return 0.0


@dataclass
class MatchResult:
    lost: object
    found: object
    score: int
    breakdown: dict


def compute_match_score(lost, found) -> MatchResult:
    category_score = 1.0 if lost.category == found.category else 0.0
    location_score = jaccard_similarity(lost.location, found.location)
    name_score = max(
        cosine_similarity(lost.item_name, found.item_name),
        levenshtein_similarity(lost.item_name, found.item_name),
    )
    description_score = cosine_similarity(lost.description, found.description)
    date_score = date_proximity_score(lost.event_date, found.event_date)

    breakdown = {
        "category": js_round(category_score * WEIGHTS["category"]),
        "location": js_round(location_score * WEIGHTS["location"]),
        "name": js_round(name_score * WEIGHTS["name"]),
        "description": js_round(description_score * WEIGHTS["description"]),
        "date": js_round(date_score * WEIGHTS["date"]),
    }
    score = sum(breakdown.values())
    return MatchResult(lost, found, score, breakdown)


def find_matches(items: Iterable, threshold: int) -> list[MatchResult]:
    items = list(items)
    lost_items = [i for i in items if i.status == "lost" and not i.recovered]
    found_items = [i for i in items if i.status == "found" and not i.recovered]
    results: list[MatchResult] = []
    for lost in lost_items:
        for found in found_items:
            result = compute_match_score(lost, found)
            if result.score >= threshold:
                results.append(result)
    results.sort(key=lambda r: r.score, reverse=True)
    return results


def build_reason(breakdown: dict, image_score: float = 0.0) -> str:
    parts: list[str] = []
    if breakdown["category"] > 0:
        parts.append("Same category")
    if breakdown["location"] >= 15:
        parts.append("Similar location")
    if breakdown["name"] >= 18:
        parts.append("Similar item name")
    if breakdown["description"] >= 10:
        parts.append("Similar description")
    if breakdown["date"] >= 7:
        parts.append("Close dates")
    if image_score >= 0.75:
        parts.append(f"Similar images ({js_round(image_score * 100)}%)")
    return " \u2022 ".join(parts) or "Potential match"
