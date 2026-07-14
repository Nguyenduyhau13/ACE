"""
Flask Backend - Main API Server
ACE-MATH: Adaptive Curriculum Engine for Mathematical Reasoning
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import os
import json
import time
from flask import Flask, request, jsonify, send_from_directory, Response, stream_with_context
from flask_cors import CORS
from dotenv import load_dotenv

# Load environment
load_dotenv(override=True)

# Add parent dir to path
sys.path.insert(0, os.path.dirname(__file__))

from data_loader import get_all_problems, get_problems_by_dataset, get_random_problem, search_similar_problems, get_dataset_stats
from module_gen import ModuleGenerator
from module_reflector import ModuleReflector
from module_curator import ModuleCurator

app = Flask(__name__)
CORS(app)

# ── Initialize Modules ─────────────────────────────────────────────────────────
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
QWEN_NGROK_URL = os.getenv("QWEN_NGROK_URL", "")

print("=" * 60)
print("  ACE-MATH System Initializing...")
print(f"  GEN+CURATOR: Qwen2.5-7B-Math @ {'ngrok ✅' if QWEN_NGROK_URL else 'NOT SET ❌'}")
gemini_status = "[OK] ✅" if GOOGLE_API_KEY and GOOGLE_API_KEY != 'your_google_gemini_api_key_here' else "[NOT SET] ❌"
print(f"  REFLECTOR:   Gemini Flash {gemini_status}")
print("=" * 60)

generator = ModuleGenerator(ngrok_url=QWEN_NGROK_URL)
reflector = ModuleReflector(api_key=GOOGLE_API_KEY)
curator = ModuleCurator(ngrok_url=QWEN_NGROK_URL)


# ── Frontend Serving ───────────────────────────────────────────────────────────
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")

@app.route("/")
def serve_index():
    return send_from_directory(FRONTEND_DIR, "index.html")

@app.route("/<path:filename>")
def serve_static(filename):
    try:
        return send_from_directory(FRONTEND_DIR, filename)
    except:
        return send_from_directory(FRONTEND_DIR, "index.html")


# ── API Endpoints ──────────────────────────────────────────────────────────────

@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "modules": {
            "GEN": {"model": "Qwen2.5-7B-Math", "transport": "ngrok", "connected": generator.connected},
            "REFLECTOR": {"model": "Gemini 1.5 Flash", "connected": reflector.gemini_ok},
            "CURATOR": {"model": "Qwen2.5-7B-Math", "transport": "ngrok", "connected": generator.connected},
        },
        "dataset_stats": get_dataset_stats()
    })


@app.route("/api/solve", methods=["POST"])
def solve():
    """
    Main endpoint: GEN → REFLECTOR → CURATOR pipeline (Streaming NDJSON)
    """
    data = request.json
    problem = data.get("problem", "").strip()
    ground_truth = data.get("ground_truth", None)
    dataset_info = data.get("dataset_info", None)
    
    if not problem:
        return jsonify({"error": "No problem provided"}), 400
    
    start_time = time.time()

    def generate_events():
        # ── Phase 1: MODULE GENERATOR ─────────────────────────────────
        gen_result = None
        reflect_result = None
        iteration = 1
        max_iterations = 1  # Reduced from 3 to 1 for faster real testing
        revision_reason = ""
        pipeline_log = []
        
        while iteration <= max_iterations:
            yield json.dumps({"type": "progress", "module": "GEN", "status": "running"}) + "\n"
            print(f"\n[PIPELINE] Iteration {iteration}/{max_iterations}")
            
            gen_result = generator.generate(problem, ground_truth, iteration, revision_reason)
            pipeline_log.append({
                "phase": "GEN",
                "iteration": iteration,
                "problem_type": gen_result.get("problem_type"),
                "status": gen_result.get("status")
            })
            
            if gen_result.get("status") == "error":
                yield json.dumps({
                    "type": "error",
                    "error": gen_result.get("error", "GEN module failed"),
                    "pipeline_log": pipeline_log
                }) + "\n"
                return
                
            yield json.dumps({"type": "progress", "module": "GEN", "status": "done"}) + "\n"
            
            # ── Phase 2: MODULE REFLECTOR ─────────────────────────────
            yield json.dumps({"type": "progress", "module": "REFLECTOR", "status": "running"}) + "\n"
            reflect_result = reflector.reflect(gen_result, ground_truth, iteration)
            pipeline_log.append({
                "phase": "REFLECTOR",
                "iteration": iteration,
                "quality_score": reflect_result.get("quality_score"),
                "should_continue": reflect_result.get("should_continue")
            })
            
            yield json.dumps({"type": "progress", "module": "REFLECTOR", "status": "done"}) + "\n"
            
            revision_reason = reflect_result.get("lesson_data", {}).get("revision_reason", "")
            if not reflect_result.get("should_continue", False):
                break
            iteration += 1
        
        # ── Phase 3: MODULE CURATOR ───────────────────────────────────
        yield json.dumps({"type": "progress", "module": "CURATOR", "status": "running"}) + "\n"
        curate_result = curator.curate(problem, gen_result, reflect_result, dataset_info)
        pipeline_log.append({
            "phase": "CURATOR",
            "approved": curate_result.get("approved"),
            "score": curate_result.get("scoring", {}).get("final_score")
        })
        yield json.dumps({"type": "progress", "module": "CURATOR", "status": "done"}) + "\n"
        
        elapsed = round(time.time() - start_time, 2)
        
        response_data = {
            "success": True,
            "elapsed_seconds": elapsed,
            "iterations_used": iteration,
            "pipeline_log": pipeline_log,
            "problem_type": gen_result.get("problem_type"),
            "solution": gen_result.get("solution"),
            "reasoning_chain": gen_result.get("reasoning_chain"),
            "trajectory": gen_result.get("trajectory"),
            "mode": gen_result.get("mode"),
            "used_rules": gen_result.get("used_rules", []),
            "ci_results": reflect_result.get("ci_results"),
            "cj_results": reflect_result.get("cj_results"),
            "matrix_check": reflect_result.get("matrix_check"),
            "lesson_data": reflect_result.get("lesson_data"),
            "feedback_metadata": reflect_result.get("feedback_metadata"),
            "quality_score": curate_result.get("scoring", {}).get("final_score"),
            "grade": curate_result.get("scoring", {}).get("grade"),
            "approved": curate_result.get("approved"),
            "curation_message": curate_result.get("message"),
            "playbook_size": curate_result.get("playbook_size"),
            "scoring_breakdown": curate_result.get("scoring", {}).get("breakdown")
        }
        
        yield json.dumps({"type": "result", "data": response_data}) + "\n"

    return Response(stream_with_context(generate_events()), mimetype='application/x-ndjson')


@app.route("/api/problems", methods=["GET"])
def get_problems():
    """Get sample problems from datasets"""
    dataset = request.args.get("dataset", None)
    limit = int(request.args.get("limit", 10))
    
    if dataset:
        problems = get_problems_by_dataset(dataset)
    else:
        problems = get_all_problems()
    
    return jsonify({
        "problems": problems[:limit],
        "total": len(problems),
        "stats": get_dataset_stats()
    })


@app.route("/api/random-problem", methods=["GET"])
def random_problem():
    """Get a random problem"""
    dataset = request.args.get("dataset", None)
    problem = get_random_problem(dataset)
    return jsonify({"problem": problem})


@app.route("/api/search-problems", methods=["GET"])
def search_problems():
    """Search for similar problems"""
    query = request.args.get("q", "")
    results = search_similar_problems(query)
    return jsonify({"results": results})


@app.route("/api/playbook", methods=["GET"])
def get_playbook():
    """Get playbook summary"""
    summary = curator.get_playbook_summary()
    return jsonify(summary)


@app.route("/api/playbook/search", methods=["GET"])
def search_playbook():
    """Search playbook"""
    query = request.args.get("q", "")
    category = request.args.get("category", None)
    results = curator.search_playbook(query, category)
    return jsonify({"results": results})


@app.route("/api/stats", methods=["GET"])
def get_stats():
    """Get system statistics"""
    playbook_summary = curator.get_playbook_summary()
    return jsonify({
        "dataset_stats": get_dataset_stats(),
        "playbook_stats": playbook_summary["stats"],
        "total_rules": playbook_summary["total_rules"],
        "qwen_connected": generator.connected,
        "gemini_connected": reflector.gemini_ok,

    })


if __name__ == "__main__":
    import psutil, os
    try:
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                for conns in proc.connections(kind='inet'):
                    if conns.laddr.port == 5000 and proc.pid != os.getpid():
                        print(f"\n[CLEANUP] Dang tieu diet tien trinh cu ({proc.pid}) dang chiem cong 5000...")
                        proc.kill()
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                pass
    except Exception:
        pass

    print("\n[START] ACE-MATH Server starting on http://localhost:5000")
    print("[INFO] Open http://localhost:5000 in your browser\n")
    sys.stdout.flush()
    app.run(debug=True, use_reloader=False, host="0.0.0.0", port=5000)

# Reloading for dataset update
