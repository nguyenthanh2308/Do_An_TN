"""Compare GPT models on a small synthetic, source-grounded exam."""
import json
import os
import time

import httpx
from dotenv import load_dotenv
from pathlib import Path


SOURCE = (
    "Quy chế giả lập: bản sao hằng ngày được giữ 7 ngày. "
    "Bản sao hằng tuần được giữ 30 ngày. "
    "Chỉ quản trị viên được khôi phục bản sao. "
    "Một lần khôi phục chỉ được thực hiện sau khi checksum khớp. "
    "Nếu bản mới nhất bị hỏng, dùng bản hợp lệ gần nhất."
)
EXPECTED = [7, 30, "quản trị viên", "checksum khớp", "bản hợp lệ gần nhất"]
QUESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "stem": {"type": "string"},
        "choices": {"type": "array", "items": {"type": "string"}},
        "answer_index": {"type": "integer"},
        "quote": {"type": "string"},
    },
    "required": ["stem", "choices", "answer_index", "quote"],
    "additionalProperties": False,
}


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Missing OPENAI_API_KEY")
    with httpx.Client(timeout=60, headers={"Authorization": f"Bearer {key}"}) as client:
        for model in ("gpt-5.4-nano", "gpt-5.4-mini", "gpt-5.4"):
            started = time.monotonic()
            try:
                response = client.post("https://api.openai.com/v1/responses", json={
                    "model": model,
                    "store": False,
                    "max_output_tokens": 1600,
                    "reasoning": {"effort": "none"},
                    "input": (
                        "Sinh đúng 5 MCQ tiếng Việt, mỗi câu có 4 lựa chọn, answer_index từ 0 tới 3, "
                        "quote nguyên văn từ nguồn. Kiểm tra lần lượt: số ngày giữ bản hằng ngày, "
                        "số ngày giữ bản hằng tuần, ai có quyền khôi phục, điều kiện checksum, "
                        "chọn bản nào khi bản mới nhất hỏng. Không thêm kiến thức ngoài nguồn. "
                        f"Nguồn: {SOURCE}"
                    ),
                    "text": {"format": {"type": "json_schema", "name": "exam", "strict": True, "schema": {
                        "type": "object",
                        "properties": {"questions": {"type": "array", "items": QUESTION_SCHEMA}},
                        "required": ["questions"],
                        "additionalProperties": False,
                    }}},
                })
            except httpx.RequestError as error:
                print(model, type(error).__name__)
                continue
            elapsed = round(time.monotonic() - started, 2)
            body = response.json()
            if response.is_error:
                print(model, response.status_code, body.get("error", {}).get("code"), elapsed)
                if response.status_code in (401, 429):
                    break
                continue
            try:
                output = next(part["text"] for item in body["output"]
                              for part in item.get("content", []) if part["type"] == "output_text")
                questions = json.loads(output)["questions"]
                valid = 0
                for question, expected in zip(questions, EXPECTED):
                    choices = question["choices"]
                    index = question["answer_index"]
                    quote = question["quote"]
                    if len(choices) != 4 or len(set(choices)) != 4 or not 0 <= index < 4 or not quote or quote not in SOURCE:
                        continue
                    answer = choices[index].casefold()
                    correct = str(expected).casefold() in answer
                    if isinstance(expected, int):
                        correct = answer.split()[0].rstrip(".,") == str(expected)
                    valid += correct
                print(model, response.status_code, len(questions), valid, elapsed, body.get("usage", {}))
            except (KeyError, StopIteration, ValueError):
                print(model, response.status_code, body.get("status"), "invalid_output", elapsed)


if __name__ == "__main__":
    main()
