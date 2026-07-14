"""
download_data.py - Download GSM8K, MATH, Olympiad datasets from HuggingFace
Saves to d:/Ace_math/data/ as JSON files
Run once: python download_data.py
"""

import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import os
import json
from datasets import load_dataset

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
os.makedirs(DATA_DIR, exist_ok=True)

def save_json(data, filename):
    path = os.path.join(DATA_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  [OK] Saved {len(data)} records -> {path}")
    return path

# ── 1. GSM8K ────────────────────────────────────────────────────
print("\n[1/3] Downloading GSM8K (Grade School Math)...")
try:
    ds = load_dataset("openai/gsm8k", "main", split="train")
    records = []
    for i, item in enumerate(ds):
        answer = item["answer"].split("####")[-1].strip() if "####" in item["answer"] else item["answer"].strip()
        records.append({
            "id": f"gsm8k_{i:04d}",
            "dataset": "GSM8K",
            "difficulty": "grade_school",
            "category": "Word Problems",
            "problem": item["question"],
            "solution": item["answer"],
            "answer": answer
        })
    save_json(records, "gsm8k.json")
    print(f"  Total: {len(records)} problems")
except Exception as e:
    print(f"  [ERR] GSM8K failed: {e}")

# ── 2. MATH (Hendrycks) ─────────────────────────────────────────
print("\n[2/3] Downloading MATH (Hendrycks Competition Math)...")
try:
    ds = load_dataset("lighteval/MATH", "all", split="train", trust_remote_code=True)
    records = []
    for i, item in enumerate(ds):
        sol = item.get("solution", "")
        answer = sol.split("\\boxed{")[-1].rstrip("}").strip() if "\\boxed{" in sol else ""
        records.append({
            "id": f"math_{i:04d}",
            "dataset": "MATH",
            "difficulty": item.get("level", "unknown"),
            "category": item.get("type", "unknown"),
            "problem": item["problem"],
            "solution": sol,
            "answer": answer
        })
    save_json(records, "math.json")
    print(f"  Total: {len(records)} problems")
except Exception as e:
    print(f"  [ERR] MATH (lighteval) failed: {e}")
    try:
        print("  Trying henderson/math dataset...")
        ds = load_dataset("hendrycks/competition_math", split="train", trust_remote_code=True)
        records = []
        for i, item in enumerate(ds):
            sol = item.get("solution", "")
            answer = sol.split("\\boxed{")[-1].rstrip("}").strip() if "\\boxed{" in sol else ""
            records.append({
                "id": f"math_{i:04d}",
                "dataset": "MATH",
                "difficulty": item.get("level", "unknown"),
                "category": item.get("type", "unknown"),
                "problem": item["problem"],
                "solution": sol,
                "answer": answer
            })
        save_json(records, "math.json")
        print(f"  Total: {len(records)} problems")
    except Exception as e2:
        print(f"  [ERR] MATH fallback also failed: {e2}")

# ── 3. Olympiad (NuminaMath-CoT) ────────────────────────────────
print("\n[3/3] Downloading Olympiad problems (NuminaMath-CoT, max 5000)...")
try:
    ds = load_dataset("AI-MO/NuminaMath-CoT", split="train")
    records = []
    for i, item in enumerate(ds):
        if i >= 5000:
            break
        records.append({
            "id": f"olympiad_{i:04d}",
            "dataset": "Olympiad",
            "difficulty": item.get("source", "competition"),
            "category": item.get("subject", "Mathematics"),
            "problem": item["problem"],
            "solution": item.get("solution", ""),
            "answer": item.get("answer", "")
        })
    save_json(records, "olympiad.json")
    print(f"  Total: {len(records)} problems")
except Exception as e:
    print(f"  [ERR] Olympiad failed: {e}")

print("\n[DONE] Files saved in:", DATA_DIR)
print("  - gsm8k.json")
print("  - math.json")
print("  - olympiad.json")
print("\nRestart Flask server to load new data.")
