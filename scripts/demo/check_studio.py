"""Kiểm chứng hai graph và checkpoint qua API local, không cần tài khoản."""
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.agentic_demo.graph import DemoGraphs


def main():
    with httpx.Client(base_url="http://127.0.0.1:2024", timeout=180, trust_env=False) as api:
        def request(method, url, **kwargs):
            response = api.request(method, url, **kwargs)
            print(method, url, response.status_code, flush=True)
            return response.raise_for_status().json()

        assistants = request("POST", "/assistants/search", json={})
        names = sorted(row["graph_id"] for row in assistants)
        print("graphs:", names)
        assert names == ["chat", "draft"]
        thread = request("POST", "/threads", json={})["thread_id"]
        path = f"/threads/{thread}"
        payload = DemoGraphs._input("Thời gian thử việc tối đa là bao lâu?", "studio-demo")
        request("POST", f"{path}/runs/wait", json={"assistant_id": "chat", "input": payload})
        state = request("GET", f"{path}/state")
        history = request("POST", f"{path}/history", json={"limit": 20})
        result = state["values"]["result"]
        print("status:", result["status"], "citations:", len(result["citations"]), "checkpoints:", len(history))
        assert result["status"] == "ok" and result["citations"] and len(history) >= 4


if __name__ == "__main__":
    main()
