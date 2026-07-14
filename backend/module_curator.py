"""
Module Curator (CU) - Quality Scoring & Playbook Storage
ACE-MATH Pipeline: Lesson Data + Feedback Metadata →
    Score quality (>4.5/5) → Update Playbook C
Uses Qwen2.5-7B-Math for refined scoring; heuristic fallback if unavailable.
"""

import json
import os
from datetime import datetime
from typing import Optional, List
from qwen_client import call_qwen

PLAYBOOK_FILE = os.path.join(os.path.dirname(__file__), "playbook.json")
QUALITY_THRESHOLD = 4.5

# ── Qwen prompt for CURATOR - English ─────────────────────────────
CURATOR_SCORE_PROMPT = """You are the MODULE CURATOR — the final academic reviewer in the ACE-MATH system.

Your job is to read a math solution and its verification report, then give it a fair and honest Quality Score (QS).

In our system architecture, QS is calculated using three mathematical criteria:
1. S_accuracy (Weight 0.5): Is the math actually right? Did they get the correct answer and justify it properly?
2. S_optimality (Weight 0.3): Is the solution elegant and efficient? (Penalize convoluted steps or looping).
3. S_generality (Weight 0.2): Does this solution teach a good general lesson, or is it just a messy hack for this specific problem?

Score each criterion from 0.0 to 5.0 naturally based on your expert judgment.
Then, compute the final score: QS = 0.5 * S_accuracy + 0.3 * S_optimality + 0.2 * S_generality.

(Solutions with QS >= 4.5 will be saved to the Knowledge Playbook for future reference).

Return ONLY valid JSON:
{
  "s_accuracy": <float>,
  "s_optimality": <float>,
  "s_generality": <float>,
  "score": <float QS>,
  "reasoning": "A concise, natural explanation of your scoring choices",
  "key_insight": "The core mathematical takeaway worth saving"
}"""


def load_playbook() -> dict:
    if os.path.exists(PLAYBOOK_FILE):
        try:
            with open(PLAYBOOK_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return {
        "version": "1.0",
        "created": datetime.now().isoformat(),
        "entries": [],
        "rules": [],
        "stats": {
            "total_problems": 0,
            "total_approved": 0,
            "by_category": {},
            "by_dataset": {}
        }
    }


def save_playbook(pb: dict):
    pb["last_updated"] = datetime.now().isoformat()
    with open(PLAYBOOK_FILE, "w", encoding="utf-8") as f:
        json.dump(pb, f, ensure_ascii=False, indent=2)


def _score_heuristic(gen_result: dict, reflect_result: dict) -> dict:
    """Heuristic scoring based on thesis formula QS = 0.5*S_acc + 0.3*S_opt + 0.2*S_gen"""
    steps = gen_result.get("trajectory", {}).get("reasoning_steps", [])
    
    ci_rate = reflect_result.get("ci_results", {}).get("pass_rate", 0.75)
    cj_rate = reflect_result.get("cj_results", {}).get("pass_rate", 0.75)
    matrix_ok = reflect_result.get("matrix_check", {}).get("all_valid", True)
    
    # S_accuracy: based on Ci(x), Cj(y) and Matrix A(x) pass rates
    s_accuracy = ((ci_rate + cj_rate) / 2.0 * 0.8 + (0.2 if matrix_ok else 0.0)) * 5.0
    
    # S_optimality: penalize if too many steps or iterations
    iteration = reflect_result.get("iteration", 1)
    step_penalty = max(0, (len(steps) - 8) * 0.2) # penalize if > 8 steps
    iter_penalty = (iteration - 1) * 0.5
    s_optimality = max(0.0, 5.0 - step_penalty - iter_penalty)
    
    # S_generality: derived from number of extracted rules and lessons
    rules_count = len(reflect_result.get("lesson_data", {}).get("extracted_rules", []))
    s_generality = min(5.0, 3.0 + rules_count)
    
    # QS formula
    qs = 0.5 * s_accuracy + 0.3 * s_optimality + 0.2 * s_generality
    
    return {
        "s_accuracy": round(s_accuracy, 2),
        "s_optimality": round(s_optimality, 2),
        "s_generality": round(s_generality, 2),
        "score": round(qs, 2)
    }


def _get_grade(score: float) -> str:
    if score >= 4.5: return "A+ ⭐⭐⭐⭐⭐"
    if score >= 4.0: return "A  ⭐⭐⭐⭐"
    if score >= 3.5: return "B+ ⭐⭐⭐"
    if score >= 3.0: return "B  ⭐⭐"
    return "C  ⭐"


class ModuleCurator:
    """
    MODULE CURATOR (CU)
    ACE-MATH Pipeline Stage 3:
      Input: Problem, Lesson Data, Feedback Metadata from REFLECTOR
      Process: Score quality (Qwen AI or heuristic)
      Output: APPROVED (score >= 4.5/5) → Update Playbook C
    """

    def __init__(self, ngrok_url: Optional[str] = None):
        self.ngrok_url = ngrok_url or os.getenv("QWEN_NGROK_URL", "")
        self.playbook = load_playbook()
        print(f"[CURATOR] Playbook loaded: {len(self.playbook['entries'])} entries, {len(self.playbook['rules'])} rules")

    def curate(self, problem: str, gen_result: dict, reflect_result: dict, dataset_info: Optional[dict] = None) -> dict:
        """
        Main curation process:
        1. Score with Qwen (or heuristic fallback)
        2. Build playbook entry
        3. If approved (>=4.5/5): save to Playbook C + update rules
        4. Update stats
        """
        scoring = self._score(problem, gen_result, reflect_result)
        entry = self._build_entry(problem, gen_result, reflect_result, scoring, dataset_info)

        if scoring["approved"]:
            self._add_to_playbook(entry, reflect_result.get("lesson_data", {}))
            self.playbook["stats"]["total_approved"] += 1

        self.playbook["stats"]["total_problems"] = self.playbook["stats"].get("total_problems", 0) + 1
        
        if "by_category" not in self.playbook["stats"]:
            self.playbook["stats"]["by_category"] = {}
        if "by_dataset" not in self.playbook["stats"]:
            self.playbook["stats"]["by_dataset"] = {}
            
        cat = gen_result.get("problem_type", "unknown")
        self.playbook["stats"]["by_category"][cat] = self.playbook["stats"]["by_category"].get(cat, 0) + 1
        if dataset_info:
            ds = dataset_info.get("dataset", "custom")
            self.playbook["stats"]["by_dataset"][ds] = self.playbook["stats"]["by_dataset"].get(ds, 0) + 1

        save_playbook(self.playbook)

        if scoring["approved"]:
            msg = f"✅ APPROVED — Score: {scoring['final_score']}/5.0 {scoring['grade']} — Saved to Playbook C!"
        else:
            msg = f"⚠️ NEEDS REVIEW — Score: {scoring['final_score']}/5.0 {scoring['grade']} — Below threshold ({QUALITY_THRESHOLD}/5)"

        return {
            "status": "curated",
            "scoring": scoring,
            "approved": scoring["approved"],
            "entry_id": entry["id"],
            "playbook_size": len(self.playbook["entries"]),
            "total_stats": self.playbook["stats"],
            "message": msg,
        }

    def _score(self, problem: str, gen_result: dict, reflect_result: dict) -> dict:
        heuristic_res = _score_heuristic(gen_result, reflect_result)
        final_score = heuristic_res["score"]
        key_insight = ""
        mode = "heuristic"
        detailed_scores = heuristic_res

        # Try Qwen for refined AI scoring
        if self.ngrok_url:
            lesson_data = reflect_result.get("lesson_data", {})
            ci_rate = reflect_result.get("ci_results", {}).get("pass_rate", 0)
            cj_rate = reflect_result.get("cj_results", {}).get("pass_rate", 0)
            matrix_ok = reflect_result.get("matrix_check", {}).get("all_valid", True)

            lessons_text = "; ".join(
                l.get("lesson", "") for l in lesson_data.get("lessons_learned", []) if l.get("lesson")
            ) or "none recorded"
            checks_summary = (
                f"Ci(x) logical checks: {ci_rate*100:.0f}% passed, "
                f"Cj(y) step checks: {cj_rate*100:.0f}% passed, "
                f"Matrix A(x) non-degenerate: {matrix_ok}"
            )

            qwen_prompt = f"""Evaluate the quality of this mathematical solution based on the QS formula: QS = 0.5*S_accuracy + 0.3*S_optimality + 0.2*S_generality.

Problem: {problem[:300]}

Solution: {gen_result.get('solution', '')[:600]}

REFLECTOR Results: 
{checks_summary}
Extracted Rules: {len(lesson_data.get('extracted_rules', []))}

Return your scores in JSON."""

            result = call_qwen(
                qwen_prompt,
                system_prompt=CURATOR_SCORE_PROMPT,
                max_tokens=300,
                temperature=0.1,
                base_url=self.ngrok_url
            )
            if result["success"]:
                import re, json as _json
                text = result["text"]
                clean_text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
                data = None
                try:
                    data = _json.loads(clean_text)
                except:
                    m = re.search(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```', clean_text)
                    if m:
                        try:
                            data = _json.loads(m.group(1))
                        except:
                            pass
                    if not data:
                        m = re.search(r'\{[\s\S]*\}', clean_text)
                        if m:
                            try:
                                data = _json.loads(m.group())
                            except:
                                pass
                
                if data:
                    try:
                        qwen_score = float(data.get("score", final_score))
                        qwen_acc = float(data.get("s_accuracy", heuristic_res["s_accuracy"]))
                        qwen_opt = float(data.get("s_optimality", heuristic_res["s_optimality"]))
                        qwen_gen = float(data.get("s_generality", heuristic_res["s_generality"]))
                        
                        # Blend heuristic + Qwen (40% heuristic, 60% Qwen)
                        detailed_scores = {
                            "s_accuracy": round(0.4 * heuristic_res["s_accuracy"] + 0.6 * qwen_acc, 2),
                            "s_optimality": round(0.4 * heuristic_res["s_optimality"] + 0.6 * qwen_opt, 2),
                            "s_generality": round(0.4 * heuristic_res["s_generality"] + 0.6 * qwen_gen, 2),
                        }
                        final_score = round(0.5 * detailed_scores["s_accuracy"] + 0.3 * detailed_scores["s_optimality"] + 0.2 * detailed_scores["s_generality"], 2)
                        key_insight = data.get("key_insight", "")
                        mode = "qwen"
                    except:
                        pass

        final_score = min(max(final_score, 0.0), 5.0)
        return {
            "final_score": final_score,
            "approved": final_score >= QUALITY_THRESHOLD,
            "grade": _get_grade(final_score),
            "key_insight": key_insight,
            "mode": mode,
            "breakdown": detailed_scores
        }

    def _build_entry(self, problem, gen_result, reflect_result, scoring, dataset_info) -> dict:
        eid = f"PB_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{len(self.playbook['entries'])+1:04d}"
        return {
            "id": eid,
            "timestamp": datetime.now().isoformat(),
            "problem": problem,
            "problem_type": gen_result.get("problem_type", "unknown"),
            "dataset": dataset_info.get("dataset", "custom") if dataset_info else "custom",
            "difficulty": dataset_info.get("difficulty", "unknown") if dataset_info else "unknown",
            "solution_summary": gen_result.get("solution", "")[:500],
            "final_answer": gen_result.get("final_answer", ""),
            "quality_score": scoring["final_score"],
            "grade": scoring["grade"],
            "key_insight": scoring.get("key_insight", ""),
            "approved": scoring["approved"],
            "iterations_needed": reflect_result.get("iteration", 1),
            "ci_pass_rate": reflect_result.get("ci_results", {}).get("pass_rate", 0),
            "cj_pass_rate": reflect_result.get("cj_results", {}).get("pass_rate", 0),
            "rules_extracted": reflect_result.get("lesson_data", {}).get("extracted_rules", []),
            "scorer_mode": scoring.get("mode", "heuristic"),
            "full_gen_result": gen_result,
            "full_reflect_result": reflect_result,
            "full_scoring": scoring,
        }

    def _add_to_playbook(self, entry: dict, lesson_data: dict):
        self.playbook["entries"].append(entry)
        
        # Knowledge Consolidation: Hợp nhất tri thức và xóa luật trùng lặp
        existing_rules = self.playbook["rules"]
        new_rules = lesson_data.get("extracted_rules", [])
        
        for new_rule in new_rules:
            # Check if this rule supersedes an existing one (same category, better formulation)
            # In a full vector DB this would use embeddings. Here we do ID/Category deduplication.
            is_redundant = False
            for i, ex_rule in enumerate(existing_rules):
                if ex_rule.get("rule_id") == new_rule.get("rule_id") or \
                   (ex_rule.get("category") == new_rule.get("category") and ex_rule.get("rule") == new_rule.get("rule")):
                    # Replace with the new rule (assuming it's refined)
                    existing_rules[i] = new_rule
                    is_redundant = True
                    break
            
            if not is_redundant:
                existing_rules.append(new_rule)
                
        self.playbook["rules"] = existing_rules

    def get_playbook_summary(self) -> dict:
        recent = sorted(
            self.playbook["entries"],
            key=lambda x: x.get("timestamp", ""),
            reverse=True
        )
        return {
            "stats": self.playbook["stats"],
            "total_rules": len(self.playbook["rules"]),
            "recent_entries": recent,
            "top_rules": self.playbook["rules"],
        }

    def search_playbook(self, query: str, category: Optional[str] = None) -> List[dict]:
        q = query.lower()
        results = []
        for entry in self.playbook["entries"]:
            if not entry.get("approved"):
                continue
            if category and entry.get("problem_type") != category:
                continue
            if any(w in entry.get("problem", "").lower() for w in q.split() if len(w) > 3):
                results.append(entry)
        return results[:5]
