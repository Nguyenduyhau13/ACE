"""
Data Loader - Load problems from GSM8K, MATH, Olympiad JSON files
Files stored in: d:/Ace_math/data/
Run backend/download_data.py first to populate the data files.
"""

import json
import os
import random
from typing import Optional, List

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")

# ── Load datasets from JSON files ─────────────────────────────────
def _load_json(filename: str) -> list:
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            print(f"[DATA] Loaded {len(data):,} problems from {filename}")
            return data
        except Exception as e:
            print(f"[DATA] ❌ Failed to load {filename}: {e}")
    else:
        print(f"[DATA] ⚠️  {filename} not found in {DATA_DIR}")
        print(f"[DATA]    Run: python backend/download_data.py")
    return []


GSM8K_DATA    = _load_json("gsm8k.json")
MATH_DATA     = _load_json("math.json")
OLYMPIAD_DATA = _load_json("olympiad.json")
VIETNAMESE_DATA = _load_json("vietnamese.json")

ALL_PROBLEMS = GSM8K_DATA + MATH_DATA + OLYMPIAD_DATA + VIETNAMESE_DATA

if ALL_PROBLEMS:
    print(f"[DATA] ✅ Total dataset: {len(ALL_PROBLEMS):,} problems loaded")
else:
    print("[DATA] ❌ No data files found. Run: python backend/download_data.py")


# ── Public API ────────────────────────────────────────────────────

def get_all_problems() -> List[dict]:
    return ALL_PROBLEMS

def get_problems_by_dataset(dataset_name: str) -> List[dict]:
    name_map = {
        "gsm8k":    "GSM8K",
        "math":     "MATH",
        "olympiad": "Olympiad",
        "vietnamese": "Vietnamese"
    }
    target = name_map.get(dataset_name.lower(), dataset_name)
    return [p for p in ALL_PROBLEMS if p.get("dataset") == target]

def get_random_problem(dataset: Optional[str] = None, difficulty: Optional[str] = None) -> Optional[dict]:
    pool = ALL_PROBLEMS
    if dataset:
        pool = get_problems_by_dataset(dataset)
    if difficulty:
        pool = [p for p in pool if difficulty.lower() in str(p.get("difficulty", "")).lower()]
    return random.choice(pool) if pool else None

def search_similar_problems(query: str, top_k: int = 5) -> List[dict]:
    """Keyword-based similarity search"""
    query_words = set(w for w in query.lower().split() if len(w) > 3)
    if not query_words:
        return []
    scored = []
    for prob in ALL_PROBLEMS:
        text = (prob.get("problem", "") + " " + prob.get("category", "")).lower()
        prob_words = set(text.split())
        overlap = len(query_words & prob_words)
        if overlap > 0:
            scored.append((overlap, prob))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:top_k]]

def get_dataset_stats() -> dict:
    return {
        "GSM8K":    len(GSM8K_DATA),
        "MATH":     len(MATH_DATA),
        "Olympiad": len(OLYMPIAD_DATA),
        "Total":    len(ALL_PROBLEMS),
        "data_dir": DATA_DIR,
    }
