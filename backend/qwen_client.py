"""
Qwen Client - Call Qwen2.5-7B-Math running on Kaggle via ngrok
Auto-detects server format: OpenAI / llama.cpp / Kaggle custom / text-generation-webui
"""

import os
import requests
import re
from typing import Optional

QWEN_TIMEOUT = 300  # seconds (increased because Kaggle GPU generation can take >2 mins for 2000 tokens)
HEADERS = {"ngrok-skip-browser-warning": "true", "Content-Type": "application/json"}

def _get_base_url() -> str:
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("QWEN_NGROK_URL="):
                    return line.strip().split("=", 1)[1].strip().strip('"').rstrip("/")
    return os.getenv("QWEN_NGROK_URL", "").rstrip("/")

def _is_valid_text(text: str) -> bool:
    if not text or len(text.strip()) < 5: return False
    if re.search(r"<(html|head|body|script|style)>", text, re.IGNORECASE): return False
    return True

def call_qwen(
    prompt: str,
    system_prompt: str = "You are a mathematical reasoning expert. Solve step by step.",
    max_tokens: int = 1024,
    temperature: float = 0.3,
    base_url: Optional[str] = None,
    model_name: str = "qwen2.5-7b-math"
) -> dict:
    base = base_url or _get_base_url()
    if not base:
        return {"success": False, "error": "QWEN_NGROK_URL not configured", "text": ""}

    full_chat_prompt = f"<|im_start|>system\n{system_prompt}<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n```json\n{{\n"
    
    # --- KAGGLE ERROR CATCHER ---
    kaggle_error_msg = "Không có lỗi Kaggle"
    
    try:
        resp = requests.post(f"{base}/generate", json={
            "prompt": full_chat_prompt, "max_new_tokens": max_tokens, "temperature": temperature
        }, timeout=None, headers=HEADERS)
        
        if resp.status_code == 200:
            data = resp.json()
            text = data.get("choices", [{}])[0].get("message", {}).get("content") or data.get("generated_text") or data.get("text", "")
            
            # Bù lại dấu { vì ta đã mồi nó trong prompt
            if not text.lstrip().startswith("{"):
                text = "{\n" + text
                
            if _is_valid_text(text):
                return {"success": True, "text": text, "format": "kaggle_custom"}
            else:
                kaggle_error_msg = f"Kaggle chạy OK nhưng trả về dữ liệu rác/trống: {text[:100]}"
        else:
            kaggle_error_msg = f"Kaggle CRASHED (Lỗi {resp.status_code}): {resp.text[:500]}"
    except Exception as e:
        kaggle_error_msg = f"Không thể kết nối ngrok: {str(e)}"
        
    # NẾU KAGGLE THẤT BẠI, IN RA LỖI THỰC SỰ LÊN WEB!!!
    return {"success": False, "error": f"LỖI TỪ KAGGLE: {kaggle_error_msg}", "text": ""}


def check_qwen_connection() -> bool:
    base = _get_base_url()
    if not base: return False

    for endpoint in ["/health", "/v1/models", "/"]:
        try:
            resp = requests.get(f"{base}{endpoint}", timeout=10, headers=HEADERS)
            if resp.status_code < 500:
                return True
        except Exception as e:
            continue
    return False
