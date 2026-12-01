"""Kiểm chứng runner thật qua HTTP và giữ log chỉ gồm số liệu demo."""
import json

import httpx

BASE = "/api/demo/run"


def run(client, question, mode):
    with client.stream("GET", f"{BASE}/stream", params={"q": question, "mode": mode}) as response:
        print(mode, "SSE HTTP", response.status_code, flush=True)
        response.raise_for_status()
        events = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")]
    row = events[-1]
    print(mode, "nodes:", [e["node"] for e in events if e["type"] == "node_start"],
          "tools:", [e["tool"] for e in events if e["type"] == "tool_start"],
          "LLM chunks:", sum(e["chunks"] for e in events if e["type"] == "llm_token"),
          "status:", row.get("status", row["type"]), "trace link:", bool(row.get("trace_url")), flush=True)
    assert row["type"] == "result"
    return row


def history(client, thread):
    response = client.get(f"{BASE}/{thread}/history")
    rows = response.raise_for_status().json()["checkpoints"]
    print("history HTTP", response.status_code, "checkpoints:", len(rows), flush=True)
    return rows


def main():
    with httpx.Client(base_url="http://127.0.0.1:8011", headers={"X-Demo-Role": "developer"},
                      timeout=200, trust_env=False) as client:
        chat = run(client, "Thời gian thử việc tối đa là bao lâu?", "chat")
        assert chat["status"] == "ok" and chat["citations"] and len(history(client, chat["thread_id"])) >= 4
        draft = run(client, "Soạn thông báo thử việc ngắn. Trước hết dùng search_law tìm thời gian thử việc tối đa. "
                    "Dùng căn cứ vừa tìm; không cần tra mẫu văn bản.", "draft")
        assert draft["status"] == "pending_review"
        thread = draft["thread_id"]
        assert history(client, thread)[0]["interrupted"]
        response = client.post(f"{BASE}/{thread}/resume", json={"approved": True})
        result = response.raise_for_status().json()
        print("resume HTTP", response.status_code, "status:", result["status"], "basis:", len(result["basis"]), flush=True)
        assert result["status"] == "ok" and result["basis"] and history(client, thread)[0]["node"] == "review"


if __name__ == "__main__":
    main()
