"""
Module Generator (GEN) - Trajectory Generation & Explanation
Uses Qwen2.5-7B-Math (via ngrok) to generate structured reasoning trajectory
ACE-MATH Pipeline: Problem P → Deconstruction (x, D, T) → Trajectory T
"""

import json
import os
import re
from typing import Optional
from qwen_client import call_qwen, check_qwen_connection
from module_curator import load_playbook

# ── Problem type detection ─────────────────────────────────────
def detect_problem_type(problem_text: str) -> str:
    p = problem_text.lower()
    if any(w in p for w in ["triangle", "circle", "area", "angle", "square", "perimeter", "inscribed", "radius", "polygon", "chord", "tangent"]):
        return "geometry"
    elif any(w in p for w in ["prime", "divisible", "integer", "modulo", "remainder", "gcd", "lcm", "factor", "digit", "divisor"]):
        return "number_theory"
    elif any(w in p for w in ["x =", "equation", "solve", "polynomial", "f(x)", "function", "variable", "roots", "quadratic", "linear"]):
        return "algebra"
    elif any(w in p for w in ["probability", "permutation", "combination", "arrange", "choose", "ways", "committee"]):
        return "combinatorics"
    elif any(w in p for w in ["derivative", "integral", "limit", "differentiable", "continuous", "calculus", "minimum", "maximum"]):
        return "calculus"
    elif any(w in p for w in ["sequence", "series", "sum", "arithmetic progression", "geometric progression", "converge"]):
        return "sequences"
    else:
        return "arithmetic"


# ── System prompt for Qwen GEN ──
GEN_SYSTEM_PROMPT = """You are a mathematical reasoning engine that solves problems using Chain of Thought (CoT).

IMPORTANT REQUIREMENT: You MUST output all thoughts, actions, observations, solutions, and reasoning entirely in Vietnamese. Do NOT use English for explanations.

Chain of Thought means: you think out loud, step by step, showing EXACTLY what you're doing and WHY at each step — not just the final answer. Each step must contain real mathematical work, not generic descriptions.

Respond with valid JSON:

{
  "problem_type": "arithmetic | algebra | geometry | number_theory | calculus | combinatorics | sequences | probability",

  "deconstruction": {
    "goal": "What exactly do we need to find or prove?",
    "givens": "What information is given? List all constraints and conditions.",
    "strategy": "What mathematical approach will you use, and why does it fit this problem?"
  },

  "reasoning_steps": [
    {
      "step": 1,
      "phase": "A specific label for what THIS step actually does — e.g. 'Setting up the harmonic mean formula', 'Applying combinatorics C(n,2)', 'Expanding the quadratic'",
      "thought": "What are you thinking right now? Why is this the right move? What could go wrong?",
      "action": "The actual mathematical operation: write out the equation, substitution, calculation, or logical deduction explicitly",
      "observation": "What did you just learn from this step? What does this result mean?"
    }
  ],

  "solution": "A clear narrative explanation of the full solution IN VIETNAMESE — as if teaching a student who got it wrong",
  "final_answer": "The answer only: a number, expression, set, or QED"
}

CoT rules:
- ALL textual values in JSON (goal, givens, strategy, thought, action, observation, solution) MUST be written in Vietnamese.
- Let the number of steps emerge naturally from the problem — a simple problem may need 3 steps, a hard one may need 8
- NEVER write generic phases like 'Phân tích' or 'Giải quyết' — the phase label must describe the specific mathematical action of that step
- In 'action': write the actual math. Show the numbers, the algebra, the formula — not descriptions of what you would do
- The final step must verify the answer: substitute back, check edge cases, or confirm against constraints
- Output only JSON, no markdown fences"""


def _parse_json_from_text(text: str) -> Optional[dict]:
    """Extract JSON from LLM text output"""
    # 1. Remove <think> blocks that might contain math braces
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
    
    try:
        return json.loads(text)
    except:
        pass
        
    # 2. Try to find markdown json blocks
    match = re.search(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```', text)
    if match:
        try:
            return json.loads(match.group(1))
        except:
            pass
            
    # 3. Fallback to extracting everything from the first { to the last }
    match = re.search(r'\{[\s\S]*\}', text)
    if match:
        try:
            return json.loads(match.group())
        except:
            pass
    return None


def _build_gen_prompt(problem: str, ground_truth: Optional[str], iteration: int,
                      rules: list = None, revision_reason: str = "") -> str:
    parts = []

    if iteration > 1:
        error_detail = f" Specifically: {revision_reason}" if revision_reason else ""
        parts.append(
            f"This is attempt {iteration}/3. Your previous solution had errors.{error_detail}\n"
            "Identify where the reasoning broke down and produce a corrected solution."
        )

    if rules:
        rule_lines = "\n".join(f"  • {r.get('rule', '')}".strip() for r in rules[:5] if r.get('rule'))
        if rule_lines:
            parts.append(f"Based on past experience with similar problems, keep these in mind:\n{rule_lines}")

    parts.append(f"Problem:\n{problem}")

    if ground_truth:
        parts.append(
            f"The correct answer is known to be: {ground_truth}\n"
            "Use this only to verify your final answer — do not work backwards from it."
        )

    parts.append("Work through this carefully and return your full reasoning as JSON.")

    return "\n\n".join(parts)


class ModuleGenerator:
    """
    MODULE GENERATOR (GEN)
    Uses Qwen2.5-7B-Math via ngrok to generate reasoning trajectory T.
    Pipeline: Problem P → Deconstruction (x, D, T) → Trajectory T → REFLECTOR
    Requires active Qwen connection — returns error if offline.
    """

    def __init__(self, ngrok_url: Optional[str] = None):
        self.ngrok_url = ngrok_url or os.getenv("QWEN_NGROK_URL", "")
        self.connected = False

        if self.ngrok_url:
            print(f"[GEN] Checking Qwen connection: {self.ngrok_url}")
            self.connected = check_qwen_connection()
            if self.connected:
                print("[GEN] ✅ Qwen2.5-7B-Math connected via ngrok")
            else:
                print("[GEN] ❌ Qwen not responding — check QWEN_NGROK_URL and Kaggle notebook")
        else:
            print("[GEN] ❌ QWEN_NGROK_URL not set in .env")

    def generate(self, problem: str, ground_truth: Optional[str] = None,
                 iteration: int = 1, revision_reason: str = "") -> dict:
        print(f"[GEN-DEBUG] generate() called with problem='{problem[:30]}...'", flush=True)
        problem_type = detect_problem_type(problem)

        if not self.connected:
            return {
                "status": "error",
                "mode": "offline",
                "iteration": iteration,
                "problem_type": problem_type,
                "error": "Qwen2.5-7B-Math is not connected. Check QWEN_NGROK_URL in .env and ensure the Kaggle notebook is running.",
                "trajectory": {"problem": problem, "reasoning_steps": [], "ground_truth": ground_truth},
                "solution": "",
                "final_answer": "",
                "reasoning_chain": "",
            }

        playbook = load_playbook()
        all_rules = playbook.get("rules", [])

        priority_order = {"high": 0, "medium": 1, "low": 2}
        relevant_rules = [
            r for r in all_rules
            if r.get("category") in (problem_type, "general", "iteration")
        ]
        relevant_rules.sort(key=lambda r: priority_order.get(r.get("priority", "low"), 2))
        rules = relevant_rules[:5]

        prompt = _build_gen_prompt(problem, ground_truth, iteration, rules, revision_reason)
        print(f"[GEN] Calling Qwen with base_url={self.ngrok_url}")
        
        result = call_qwen(
            prompt,
            system_prompt=GEN_SYSTEM_PROMPT,
            max_tokens=3000,
            temperature=0.2,
            base_url=self.ngrok_url
        )
        print(f"[GEN] Call result: success={result.get('success')}, error={result.get('error')}")

        if not result["success"]:
            print(f"[GEN] Qwen call failed: {result['error']}")
            return {
                "status": "error",
                "mode": "offline",
                "iteration": iteration,
                "problem_type": problem_type,
                "error": f"Qwen call failed: {result['error']}",
                "trajectory": {"problem": problem, "reasoning_steps": [], "ground_truth": ground_truth},
                "solution": "",
                "final_answer": "",
                "reasoning_chain": "",
            }

        raw_text = result["text"]
        parsed = _parse_json_from_text(raw_text)

        if parsed:
            problem_type_parsed = parsed.get("problem_type", problem_type)
            if problem_type_parsed:
                problem_type = problem_type_parsed
            steps = parsed.get("reasoning_steps", [])
            deconstruct = parsed.get("deconstruction", {})
            solution = parsed.get("solution", raw_text)
            final_answer = parsed.get("final_answer", "")
        else:
            steps = []
            deconstruct = {}
            solution = raw_text
            final_answer = ""

        reasoning_chain = "\n\n".join([
            f"**[Step {s.get('step', i+1)}] {s.get('phase', '')}**\n"
            f"💭 Thought: {s.get('thought', '')}\n"
            f"⚡ Action: {s.get('action', '')}\n"
            f"👁️ Observation: {s.get('observation', '')}"
            for i, s in enumerate(steps)
        ]) if steps else raw_text

        return {
            "status": "success",
            "mode": f"qwen_{result.get('format', 'api')}",
            "iteration": iteration,
            "problem_type": problem_type,
            "trajectory": {
                "problem": problem,
                "deconstruction": {
                    "goal": deconstruct.get("goal", ""),
                    "givens": deconstruct.get("givens", ""),
                    "strategy": deconstruct.get("strategy", ""),
                },
                "reasoning_steps": steps,
                "ground_truth": ground_truth,
            },
            "solution": solution,
            "final_answer": final_answer,
            "reasoning_chain": reasoning_chain,
            "used_rules": rules
        }
