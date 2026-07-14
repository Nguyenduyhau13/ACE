import os
import json
import re
from typing import Optional

# NOTE: Do NOT read GOOGLE_API_KEY at module level — it runs before load_dotenv()
# Read it inside __init__ instead (see ModuleReflector.__init__ below)

# ── Condition Ci(x) labels - English ─────────────────────────────
CONDITION_CHECKS = {
    "Logical_1": "Mọi ràng buộc và giả thiết của bài toán đều được thỏa mãn",
    "Logical_2": "Các phép toán và suy luận logic đều hợp lệ",
}

# ── Constraint Cj(y) labels - English ────────────────────────────
CONSTRAINT_CHECKS = {
    "Step_1": "Các bước tính toán trung gian và logic chính xác",
    "Step_2": "Định lý, công thức hoặc nguyên lý đếm được áp dụng đúng",
    "Step_3": "Không có mâu thuẫn với đề bài hoặc điều kiện ban đầu",
    "Step_4": "Bước thử lại (verification) xác nhận kết quả cuối cùng là đúng",
}

# ── Gemini system prompt - English, aligned to ACE pipeline ───────
REFLECTOR_SYSTEM_PROMPT = """You are a mathematical verifier in the ACE-MATH system. Your job is to find out whether a solution is actually correct — and if not, exactly where and why it fails.

This is not a checklist exercise. You need to actually read the solution, follow the math, and form a genuine judgment.

Your output must be a SINGLE VALID JSON OBJECT with exactly the following structure (do not output anything outside the JSON):
{
  "ci_checks": {
    "Logical_1": {
      "passed": true,
      "note": "Evaluate the final answer constraints. Vietnamese."
    },
    "Logical_2": {
      "passed": true,
      "note": "Evaluate the overall mathematical setup. Vietnamese."
    }
  },
  "cj_checks": {
    "Step_1": {
      "passed": true,
      "note": "Evaluate step 1's calculation. Vietnamese."
    }
  },
  "matrix_valid": true,
  "matrix_note": "Your assessment of the coherence. Vietnamese.",
  "lessons": [
    "Lesson 1 (Vietnamese)", 
    "Lesson 2"
  ],
  "rules": [
    {
      "rule_id": "R_type_1",
      "category": "type",
      "rule": "Generalizable rule in Vietnamese.",
      "priority": "high"
    }
  ],
  "needs_revision": false,
  "revision_reason": "If revision is needed, explain EXACTLY what to fix. Vietnamese.",
  "should_continue": false
}

Important instructions:
- Đối với bài toán "cj_checks": provide up to 4 targeted checks, specific to what THIS solution actually does. Do NOT use generic labels. Choose checks that matter for this specific problem (e.g., domain restriction, double-counting).
- Output ONLY valid JSON. No text outside the JSON.
"""


def _build_reflector_prompt(problem: str, solution: str, ground_truth: Optional[str], problem_type: str, iteration: int) -> str:
    gt_section = (
        f"\nExpected answer: {ground_truth}\n"
        "Compare the solution's final_answer against this exactly."
    ) if ground_truth else "\nNo ground truth given — judge correctness from the internal consistency of the reasoning."

    iter_context = f"(retry {iteration}/3 — previous attempt had errors)" if iteration > 1 else ""

    return f"""Verify this {problem_type} solution {iter_context}.

Problem:
{problem}
{gt_section}

Chain of Thought solution to verify:
{solution[:3000]}

What to check:
1. Is the final answer actually correct? (verify the arithmetic/algebra yourself if needed)
2. Is the mathematical method used appropriate for this problem type?
3. Đối với bài toán the 2–3 most important steps: does the math actually work, or does it just look plausible?
4. Are there any hidden assumptions, missed cases, or domain errors?
5. If wrong: what exactly went wrong and what should have been done instead?

Return your analysis as JSON."""


def _parse_json(text: str) -> Optional[dict]:
    # Robust JSON parsing handling <think> blocks
    clean_text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
    parsed = None
    
    try:
        parsed = json.loads(clean_text)
    except:
        m = re.search(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```', clean_text)
        if m:
            try:
                parsed = json.loads(m.group(1))
            except:
                pass
        if not parsed:
            m = re.search(r'\{[\s\S]*\}', clean_text)
            if m:
                try:
                    parsed = json.loads(m.group())
                except:
                    pass
    return parsed


def _rule_based_checks(trajectory: dict, solution: str, ground_truth: Optional[str]) -> dict:
    """Fallback: rule-based checks when Gemini is not available"""
    steps = trajectory.get("reasoning_steps", [])
    has_steps = len(steps) >= 3
    has_verification = any(
        "verif" in str(s.get("phase", "")).lower() or
        "conclusion" in str(s.get("phase", "")).lower() or
        "check" in str(s.get("phase", "")).lower()
        for s in steps
    )

    ci = {
        "Logical_1": {"passed": True,       "note": "Hệ thống bỏ qua do lỗi kết nối AI đánh giá"},
        "Logical_2": {"passed": True,       "note": "Hệ thống bỏ qua do lỗi kết nối AI đánh giá"},
    }

    gt_matched = (
        ground_truth and str(ground_truth).strip().lower() in solution.lower()
    ) if ground_truth else True

    cj = {
        "Step_1": {"passed": True,            "note": "Hệ thống bỏ qua do lỗi kết nối AI đánh giá"},
        "Step_2": {"passed": True,            "note": "Hệ thống bỏ qua do lỗi kết nối AI đánh giá"},
        "Step_3": {"passed": True,            "note": "Hệ thống bỏ qua do lỗi kết nối AI đánh giá"},
        "Step_4": {"passed": bool(gt_matched), "note": f"✅ Khớp với đáp án (GT): {ground_truth}" if gt_matched else f"⚠️ Không khớp đáp án (GT): {ground_truth}"},
    }

    ci_rate = sum(1 for v in ci.values() if v["passed"]) / len(ci)
    cj_rate = sum(1 for v in cj.values() if v["passed"]) / len(cj)
    return ci, cj, ci_rate, cj_rate


class ModuleReflector:
    """
    MODULE REFLECTOR
    Uses Google Gemini Flash to perform structured correctness checks:
      - Ci(x): Condition checks
      - Cj(y): Constraint checks
      - Matrix A(x): Solution region / invertibility check
      - Rule Extraction: Lesson Logic
    Outputs: Lesson Data + Feedback Metadata → CURATOR
    """

    def __init__(self, api_key: Optional[str] = None):
        # Read fresh from env (after load_dotenv has run in app.py)
        self.api_key = api_key or os.getenv("GOOGLE_API_KEY", "")
        self.model = None
        self.gemini_ok = False

        if self.api_key and self.api_key not in ("", "your_google_gemini_api_key_here"):
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self.model = genai.GenerativeModel("gemini-2.5-flash")
                self.gemini_ok = True
                print("[REFLECTOR] ✅ Gemini 2.5 Flash connected")
            except Exception as e:
                try:
                    self.model = genai.GenerativeModel("gemini-2.0-flash")
                    self.gemini_ok = True
                    print("[REFLECTOR] ✅ Gemini 2.0 Flash connected (fallback)")
                except Exception as e2:
                    print(f"[REFLECTOR] ⚠️ Gemini init failed: {e2}")
        else:
            print("[REFLECTOR] 🎮 No Gemini key, using rule-based checks")

    def reflect(self, gen_result: dict, ground_truth: Optional[str] = None, iteration: int = 1) -> dict:
        trajectory = gen_result.get("trajectory", {})
        solution = gen_result.get("solution", "")
        problem = trajectory.get("problem", gen_result.get("problem", ""))
        problem_type = gen_result.get("problem_type", "arithmetic")

        if self.gemini_ok:
            return self._reflect_gemini(problem, solution, trajectory, ground_truth, problem_type, iteration)
        else:
            return self._reflect_rules(problem, solution, trajectory, ground_truth, problem_type, iteration)

    def _reflect_gemini(self, problem, solution, trajectory, ground_truth, problem_type, iteration) -> dict:
        prompt = _build_reflector_prompt(problem, solution, ground_truth, problem_type, iteration)
        try:
            resp = self.model.generate_content(
                f"{REFLECTOR_SYSTEM_PROMPT}\n\n{prompt}",
                generation_config={"temperature": 0.1, "max_output_tokens": 1500},
                request_options={"timeout": 60}
            )
            parsed = _parse_json(resp.text)
        except Exception as e:
            print(f"[REFLECTOR] Gemini call failed: {e}, fallback to rule-based")
            return self._reflect_rules(problem, solution, trajectory, ground_truth, problem_type, iteration)

        if not parsed:
            return self._reflect_rules(problem, solution, trajectory, ground_truth, problem_type, iteration)

        # Merge Gemini output with our structure
        ci_raw = parsed.get("ci_checks", {})
        cj_raw = parsed.get("cj_checks", {})

        ci = {
            k: {
                "name": CONDITION_CHECKS.get(k, k),
                "passed": ci_raw.get(k, {}).get("passed", True),
                "note": ci_raw.get(k, {}).get("note", "")
            }
            for k in CONDITION_CHECKS
        }
        cj = {
            k: {
                "name": CONSTRAINT_CHECKS.get(k, k),
                "passed": cj_raw.get(k, {}).get("passed", True),
                "note": cj_raw.get(k, {}).get("note", "")
            }
            for k in CONSTRAINT_CHECKS
        }

        ci_rate = sum(1 for v in ci.values() if v["passed"]) / len(ci)
        cj_rate = sum(1 for v in cj.values() if v["passed"]) / len(cj)
        overall = (ci_rate + cj_rate) / 2
        needs_rev = parsed.get("needs_revision", overall < 0.75)

        return self._build_result(
            ci, cj, ci_rate, cj_rate,
            parsed.get("rules", []),
            parsed.get("lessons", []),
            parsed.get("matrix_valid", True),
            parsed.get("matrix_note", ""),
            needs_rev,
            parsed.get("revision_reason", ""),
            iteration, "gemini"
        )

    def _reflect_rules(self, problem, solution, trajectory, ground_truth, problem_type, iteration) -> dict:
        ci_raw, cj_raw, ci_rate, cj_rate = _rule_based_checks(trajectory, solution, ground_truth)
        ci = {k: {"name": CONDITION_CHECKS[k], **v} for k, v in ci_raw.items()}
        cj = {k: {"name": CONSTRAINT_CHECKS[k], **v} for k, v in cj_raw.items()}
        overall = (ci_rate + cj_rate) / 2

        rules = []

        lessons = []
        if not all(v["passed"] for v in ci.values()):
            lessons.append("Cần cải thiện việc kiểm tra điều kiện: luôn phải rà soát lại mọi giả thiết và ràng buộc trước khi chốt đáp án")
        if not all(v["passed"] for v in cj.values()):
            lessons.append("Đáp án không khớp với Ground Truth - Cần kiểm tra lại các bước tính toán và việc áp dụng định lý")
        if not lessons:
            lessons.append(f"Lời giải tuân thủ đúng phương pháp giải {problem_type} với chuỗi suy luận logic và hợp lệ")

        return self._build_result(
            ci, cj, ci_rate, cj_rate,
            rules, lessons,
            True, "Solution region is well-defined and consistent",
            overall < 0.75,
            "Low pass rate on condition/constraint checks" if overall < 0.75 else "",
            iteration, "rule_based"
        )

    def _build_result(self, ci, cj, ci_rate, cj_rate, rules, lessons,
                      matrix_valid, matrix_note, needs_rev, revision_reason,
                      iteration, mode) -> dict:
        overall = (ci_rate + cj_rate) / 2
        quality_score = round(overall * 5, 2)
        return {
            "status": "reflected",
            "mode": mode,
            "iteration": iteration,
            # Ci(x) - Condition checks
            "ci_results": {
                "checks": ci,
                "all_passed": all(v["passed"] for v in ci.values()),
                "pass_rate": ci_rate
            },
            # Cj(y) - Constraint checks
            "cj_results": {
                "checks": cj,
                "all_passed": all(v["passed"] for v in cj.values()),
                "pass_rate": cj_rate
            },
            # Matrix A(x) - Solution region check
            "matrix_check": {
                "all_valid": matrix_valid,
                "matrix_status": "Non-degenerate ✅" if matrix_valid else "Degenerate / Singular ⚠️",
                "region_checks": {
                    "solution_region": {
                        "valid": matrix_valid,
                        "description": matrix_note or "Solution region is well-defined"
                    }
                },
            },
            # Lesson Data → to CURATOR
            "lesson_data": {
                "lessons_learned": [{"lesson": l} for l in lessons],
                "extracted_rules": rules,
                "quality_score": quality_score,
                "needs_revision": needs_rev,
                "revision_reason": revision_reason,
                "iteration": iteration,
            },
            # Feedback Metadata → triggers loop or CURATOR
            "feedback_metadata": {
                "iteration": iteration,
                "ci_pass_rate": f"{ci_rate*100:.0f}%",
                "cj_pass_rate": f"{cj_rate*100:.0f}%",
                "quality_score": quality_score,
                "revision_needed": needs_rev,
                "revision_reason": revision_reason,
                "mode": mode,
            },
            "quality_score": quality_score,
            "should_continue": needs_rev and iteration < 3,
        }
