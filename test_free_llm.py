#!/usr/bin/env python3
"""
Test Direct Google AI Studio REST API (Gemini Generation & Text Embedding)
Author: Antigravity (Collaborating with Hermes)
Reference: SRS v1.4 & SYSTEM_ARCHITECTURE v1.3
"""

import os
import sys
import time
import json
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, List, Optional

# Force UTF-8 on Windows console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

# Paths
WORKSPACE_DIR = Path(__file__).resolve().parent
ENV_PATH = WORKSPACE_DIR / ".env"

# Models configuration
GENERATION_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemma-4-26b-a4b-it",
    "gemini-3.8-flash",
]
EMBEDDING_MODEL = "gemini-embedding-001"
EXPECTED_EMBEDDING_DIM = 768

TEST_GEN_PROMPT = "Chào bạn! Hãy trả lời ngắn gọn trong 1 câu: Thủ đô của Việt Nam là gì?"
TEST_EMBED_TEXT = "Học liệu phục vụ sinh câu hỏi tự động theo chuẩn SRS v1.4 và kiến trúc v1.3."


def load_or_create_env() -> Dict[str, str]:
    """Đọc file .env, nếu chưa có sẽ tự động khởi tạo file mẫu."""
    env_vars: Dict[str, str] = {}
    
    if not ENV_PATH.exists():
        default_content = (
            "# Google AI Studio Gemini API Key\n"
            "# Lấy API key miễn phí tại: https://aistudio.google.com/app/apikey\n"
            "GEMINI_API_KEY=your_gemini_api_key_here\n"
        )
        try:
            with open(ENV_PATH, "w", encoding="utf-8") as f:
                f.write(default_content)
            print(f"[*] Đã tự động tạo file cấu hình mẫu tại: {ENV_PATH}")
        except Exception as e:
            print(f"[!] Không thể tạo file .env: {e}")

    # Đọc file .env
    if ENV_PATH.exists():
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, val = line.split("=", 1)
                    env_vars[key.strip()] = val.strip().strip("'\"")

    return env_vars


def is_valid_key(api_key: Optional[str]) -> bool:
    """Kiểm tra xem API key có hợp lệ hay vẫn là placeholder/rỗng."""
    if not api_key:
        return False
    key_clean = api_key.strip()
    placeholder_values = {
        "",
        "your_key_here",
        "your_gemini_key_here",
        "placeholder",
        "none",
    }
    if key_clean.lower() in placeholder_values:
        return False
    if "your_key" in key_clean.lower():
        return False
    return True


def test_generation_model(model_name: str, api_key: str, prompt: str) -> Dict[str, Any]:
    """Test REST API :generateContent của Google AI Studio."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ],
        "generationConfig": {
            "maxOutputTokens": 150,
            "temperature": 0.2
        }
    }

    start_time = time.perf_counter()
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)

    result = {
        "model": model_name,
        "type": "generation",
        "status_code": None,
        "latency_sec": 0.0,
        "prompt_tokens": 0,
        "candidates_tokens": 0,
        "total_tokens": 0,
        "answer": "",
        "success": False,
        "error": None,
    }

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            elapsed = time.perf_counter() - start_time
            result["latency_sec"] = round(elapsed, 3)
            result["status_code"] = resp.status
            body = json.loads(resp.read().decode("utf-8"))

            candidates = body.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    result["answer"] = parts[0].get("text", "").strip()

            usage = body.get("usageMetadata", {})
            result["prompt_tokens"] = usage.get("promptTokenCount", 0)
            result["candidates_tokens"] = usage.get("candidatesTokenCount", 0)
            result["total_tokens"] = usage.get("totalTokenCount", 0)
            result["success"] = True

    except urllib.error.HTTPError as e:
        elapsed = time.perf_counter() - start_time
        result["latency_sec"] = round(elapsed, 3)
        result["status_code"] = e.code
        try:
            err_body = e.read().decode("utf-8")
            err_json = json.loads(err_body)
            result["error"] = err_json.get("error", {}).get("message", err_body[:200])
        except Exception:
            result["error"] = str(e)
    except Exception as e:
        elapsed = time.perf_counter() - start_time
        result["latency_sec"] = round(elapsed, 3)
        result["error"] = str(e)

    return result


def test_embedding_model(model_name: str, api_key: str, text: str) -> Dict[str, Any]:
    """Test REST API :embedContent của Google AI Studio và kiểm tra số chiều vector."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:embedContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "model": f"models/{model_name}",
        "content": {
            "parts": [{"text": text}]
        },
        "outputDimensionality": EXPECTED_EMBEDDING_DIM
    }

    start_time = time.perf_counter()
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)

    result = {
        "model": model_name,
        "type": "embedding",
        "status_code": None,
        "latency_sec": 0.0,
        "dimension": 0,
        "is_768_dim": False,
        "success": False,
        "error": None,
    }

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            elapsed = time.perf_counter() - start_time
            result["latency_sec"] = round(elapsed, 3)
            result["status_code"] = resp.status
            body = json.loads(resp.read().decode("utf-8"))

            embedding = body.get("embedding", {})
            values = embedding.get("values", [])
            result["dimension"] = len(values)
            result["is_768_dim"] = (len(values) == EXPECTED_EMBEDDING_DIM)
            result["success"] = True

    except urllib.error.HTTPError as e:
        elapsed = time.perf_counter() - start_time
        result["latency_sec"] = round(elapsed, 3)
        result["status_code"] = e.code
        try:
            err_body = e.read().decode("utf-8")
            err_json = json.loads(err_body)
            result["error"] = err_json.get("error", {}).get("message", err_body[:200])
        except Exception:
            result["error"] = str(e)
    except Exception as e:
        elapsed = time.perf_counter() - start_time
        result["latency_sec"] = round(elapsed, 3)
        result["error"] = str(e)

    return result


def main():
    print("=" * 80)
    print("    KIỂM TRA TRỰC TIẾP GOOGLE AI STUDIO REST API (GENERATION & EMBEDDING)")
    print("=" * 80)

    # Đọc cấu hình từ .env hoặc môi trường
    env_vars = load_or_create_env()
    api_key = env_vars.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")

    if not is_valid_key(api_key):
        print("\n[!] CẢNH BÁO: CHƯA CẤU HÌNH GEMINI_API_KEY HỢP LỆ")
        print("-" * 80)
        print("Trạng thái hiện tại: GEMINI_API_KEY đang trống hoặc là giá trị mặc định ('your_key_here').")
        print("\nHƯỚNG DẪN THỰC HIỆN:")
        print("  1. Truy cập https://aistudio.google.com/app/apikey và tạo API Key miễn phí.")
        print(f"  2. Mở file: {ENV_PATH}")
        print("  3. Cập nhật dòng:")
        print("     GEMINI_API_KEY=AIzaSy...")
        print("  4. Chạy lại script này để kiểm tra kết nối trực tiếp.")
        print("-" * 80)
        print("[*] Script tạm dừng. Sẵn sàng hoạt động ngay khi bạn điền key vào .env.")
        sys.exit(0)

    masked_key = f"{api_key[:6]}...{api_key[-4:]}" if len(api_key) > 10 else "***"
    print(f"[*] File cấu hình  : {ENV_PATH}")
    print(f"[*] GEMINI_API_KEY : {masked_key} (Đã sẵn sàng)")
    print("-" * 80)

    gen_results = []
    print("\n--- [1] KIỂM TRA GENERATION MODELS (:generateContent) ---")
    for model in GENERATION_MODELS:
        print(f"-> Gửi request tới '{model}'...", end="", flush=True)
        res = test_generation_model(model, api_key, TEST_GEN_PROMPT)
        gen_results.append(res)
        if res["success"]:
            print(f" [OK] {res['status_code']} | {res['latency_sec']}s | Tokens in/out: {res['prompt_tokens']}/{res['candidates_tokens']}")
            print(f"   Câu trả lời: {res['answer']}")
        else:
            print(f" [FAIL] HTTP {res['status_code']} | {res['latency_sec']}s | Lỗi: {res['error']}")

    print("\n--- [2] KIỂM TRA EMBEDDING MODEL (:embedContent) ---")
    print(f"-> Gửi request tới '{EMBEDDING_MODEL}'...", end="", flush=True)
    embed_res = test_embedding_model(EMBEDDING_MODEL, api_key, TEST_EMBED_TEXT)
    if embed_res["success"]:
        dim_status = "ĐÚNG 768 chiều (Khớp SRS v1.4)" if embed_res["is_768_dim"] else f"LỆCH ({embed_res['dimension']} chiều)"
        print(f" [OK] {embed_res['status_code']} | {embed_res['latency_sec']}s | Chiều vector: {embed_res['dimension']} -> {dim_status}")
    else:
        print(f" [FAIL] HTTP {embed_res['status_code']} | {embed_res['latency_sec']}s | Lỗi: {embed_res['error']}")

    # Bảng tổng kết
    print("\n" + "=" * 80)
    print("                             BẢNG TỔNG HỢP KẾT QUẢ")
    print("=" * 80)
    print(f"{'Tên Model':<24} | {'Tác vụ':<12} | {'HTTP':<6} | {'Latency':<8} | {'Chi tiết / Tokens':<20}")
    print("-" * 80)
    for r in gen_results:
        status_str = str(r["status_code"]) if r["status_code"] else "ERR"
        tokens_info = f"In: {r['prompt_tokens']} / Out: {r['candidates_tokens']}" if r["success"] else "Lỗi kết nối"
        print(f"{r['model']:<24} | {'Generation':<12} | {status_str:<6} | {r['latency_sec']:.2f}s   | {tokens_info:<20}")
    
    status_str = str(embed_res["status_code"]) if embed_res["status_code"] else "ERR"
    embed_info = f"Dim: {embed_res['dimension']} (768: {'OK' if embed_res['is_768_dim'] else 'Lệch'})" if embed_res["success"] else "Lỗi kết nối"
    print(f"{embed_res['model']:<24} | {'Embedding':<12} | {status_str:<6} | {embed_res['latency_sec']:.2f}s   | {embed_info:<20}")
    print("=" * 80)

    # Lưu kết quả JSON
    output_json = WORKSPACE_DIR / "Document" / "evidence" / "model-smoke-tests" / "llm_test_results.json"
    output_json.parent.mkdir(parents=True, exist_ok=True)
    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(
            {
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "provider": "Google AI Studio Direct REST API",
                "generation_results": gen_results,
                "embedding_result": embed_res,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"\n[v] Toàn bộ kết quả đã được ghi vào: {output_json}")


if __name__ == "__main__":
    main()
