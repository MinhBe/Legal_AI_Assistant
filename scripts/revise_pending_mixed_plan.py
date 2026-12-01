"""One-off repair of the user's existing pending mixed request. No inference."""
import json
import httpx
from pathlib import Path

CASE_ID = "04562b61dbe04fa0b6d325abba929a41"
OLD_HASH = "7b10da14a282e489d3b859e95429db457f7cce257bfe5eef84aa7c1db605a125"
REQUEST = "tôi cần Agent 1 và 3 tra cứu các kênh thông tin của chính phủ để lấy thêm thông tin, sau đó để agent 2 tổng hợp , đồng thời agent 1 và agent 3 tìm cho tôi thông tin về game GTA 6  về việc thành phố leonidas có gì, trợ lý A cố gắng phân việc để agent 1 và agent 2 không bị vướng nhau, sau đó tổng hợp lại gửi cho agent 2 hậu kiểm, sau đó agent 3 tổng hợp lại thông tin chi tiết và gửi cho khách"


def corrected_plan(aliases):
    def task(n, wave, scope, op, cover, group, title, instruction, source="none", query=""):
        return {"agent_id": aliases[n], "wave": wave, "scope": scope,
                "operation": op, "covers": [cover] if cover else [], "group": group,
                "title": title, "instruction": instruction, "source": source,
                "search_query": query}
    return {
        "summary": "Agent 1 và 3 tìm nguồn Chính phủ; Agent 2 tổng hợp pháp luật, đồng thời Agent 1 và 3 tìm thông tin GTA 6 cho luật sư. Hai nhánh được tổng hợp và Agent 2 hậu kiểm riêng. Agent 3 soạn bản cuối cho khách, luật sư duyệt trước khi gửi.",
        "case_scope": "Các thay đổi về pháp luật bảo hiểm xã hội và lao động năm 2026 từ nguồn chính thức của Nhà nước; tổng hợp, hậu kiểm và soạn bản trả lời khách.",
        "lawyer_scope": "Tìm thông tin về GTA 6, bang Leonida (người dùng gọi là thành phố Leonidas), địa điểm và nội dung đã công bố; xác minh tên và nguồn, phân biệt thông tin chính thức với đồn đoán. Kết quả chỉ dành cho luật sư.",
        "private_note": "",
        "tasks": [
            task(1,1,"case","search","R1","Tra cứu nguồn Chính phủ","Tra cứu quy định BHXH mới",
                 "Tìm văn bản về bảo hiểm xã hội ban hành hoặc có hiệu lực trong năm 2026 từ Công báo, Cổng Chính phủ, cơ sở dữ liệu pháp luật quốc gia và BHXH Việt Nam. Chỉ xác nhận thông tin có bằng chứng.","official_web","Văn bản BHXH mới hoặc có hiệu lực năm 2026 trên các kênh chính thức"),
            task(3,1,"case","search","R1","Tra cứu nguồn Chính phủ","Tra cứu quy định lao động mới",
                 "Tìm văn bản và hướng dẫn về lao động ban hành hoặc có hiệu lực năm 2026 từ kênh Chính phủ và cơ quan có thẩm quyền; phân biệt văn bản mới, hiệu lực và quy định chuyển tiếp.","official_web","Hướng dẫn chính thức về lao động năm 2026, hiệu lực và văn bản thay thế"),
            task(2,2,"case","synthesize","R2","Tổng hợp pháp luật","Tổng hợp kết quả của Agent 1 và 3",
                 "Tổng hợp riêng hai đầu ra pháp luật của giai đoạn 1, nêu điểm có nguồn, điểm chưa xác minh. Chỉ dùng kết quả thuộc phạm vi hồ sơ."),
            task(1,2,"lawyer","search","R3","Tra cứu GTA 6 cho luật sư","Tìm thông tin về Leonida",
                 "Tìm thông tin Rockstar Games công bố về bang Leonida, Vice City và các địa điểm. Xác minh tên chính xác và phân biệt với tin đồn.","external_web","GTA 6 Rockstar Games Leonida locations official"),
            task(3,2,"lawyer","search","R3","Tra cứu GTA 6 cho luật sư","Đối chiếu địa điểm và hoạt động",
                 "Tìm thông tin về các khu vực và hoạt động ở Leonida từ nguồn chính thức và nguồn đáng tin cậy; ghi rõ điều chưa xác nhận.","external_web","GTA VI Leonida places activities Rockstar official information"),
            task(2,3,"case","review","R4","Hậu kiểm pháp luật","Hậu kiểm bản tổng hợp pháp luật",
                 "Kiểm tra bản tổng hợp của Agent 2 với hai kết quả pháp luật giai đoạn 1; không khẳng định đã tra cứu nếu thiếu nguồn. Ghi lỗi, điều cần xác minh và hướng sửa."),
            task(3,3,"lawyer","synthesize",None,"Tổng hợp GTA 6","Tổng hợp hai kết quả GTA 6",
                 "Kết hợp đầu ra GTA 6 của Agent 1 và 3, lập bản tổng hợp dành riêng cho luật sư để Agent 2 hậu kiểm."),
            task(2,4,"lawyer","review","R4","Hậu kiểm GTA 6","Hậu kiểm thông tin GTA 6",
                 "Kiểm tra bản tổng hợp GTA 6 của Agent 3, đối chiếu hai đầu ra tra cứu. Hoàn thiện ghi chú cho luật sư, không gửi khách."),
            task(3,5,"case","customer_reply","R5","Bản cuối gửi khách","Tổng hợp chi tiết và đề nghị gửi khách",
                 "Dùng kết quả pháp luật đã tổng hợp và hậu kiểm để viết bản trả khách tự nhiên, đủ chi tiết có căn cứ. Chưa có nguồn thì nói rõ giới hạn. Không đưa nội dung ngoài phạm vi hồ sơ hay ghi chú nội bộ vào bản gửi khách. Chờ luật sư duyệt.")
        ]
    }


def main():
    with httpx.Client(base_url="http://127.0.0.1:8766",timeout=12,trust_env=False,
                      headers={"X-LawVN-Demo-Account":"lawyer-a"}) as h:
        path="/api/desk/cases/"+CASE_ID
        c=h.get(path).raise_for_status().json()
        r=c["run"]
        assert c["status"]=="WAITING_PLAN", "Case changed; do not edit"
        assert r["plan_hash"]==OLD_HASH and r["instruction"].strip()==REQUEST, "Original revision changed"
        assert not c.get("delivery")
        assert all(not s["attempt"] for s in r["steps"] if s["stage"]!="PLAN")
        aliases={int(a["id"].split("-")[-1]):a["ref"] for a in r["candidates"]}
        plan=corrected_plan(aliases)
        response=h.post("/api/manage/cases/"+CASE_ID+"/revise",json={
            "run_id":r["id"],"sha256":OLD_HASH,"plan":plan})
        if not response.is_success:
            raise RuntimeError(str(response.status_code)+" "+response.text[:500])
        out=h.get(path).raise_for_status().json()
        new=out["run"]
        assert out["status"]=="WAITING_PLAN" and new["id"]==r["id"]
        assert new["plan_hash"]!=OLD_HASH
        assert new["plan_history"][-1]["sha256"]==OLD_HASH
        assert new["steps"][0]["receipt"]==r["steps"][0]["receipt"]
        assert new["steps"][-1]["agent"]=="agent-03"
        assert len(new["steps"])==10 and len(new["plan"]["requirements"])==5
        assert all(not s["attempt"] for s in new["steps"][1:])
        assert h.get(path,headers={"X-LawVN-Demo-Account":"customer-x"}).raise_for_status().json()["reply"] is None
        summary={"case_code":out["case_code"],"run_id":new["id"],"status":out["status"],
                 "old_hash":OLD_HASH,"new_hash":new["plan_hash"],"origin":new["plan_origin"],
                 "new_dahl_calls":0,"requirements":new["plan"]["requirements"],
                 "assignments":[{k:s.get(k) for k in ("agent_name","stage","title","scope","wave","operation","covers","status","source_need")} for s in new["steps"]]}
        Path(r"E:\LawVN-Lab\artifacts\v55-unified-mixed-plan-repair.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
        print("REVISED",out["case_code"],out["status"],new["plan_origin"],new["plan_hash"])
        for s in summary["assignments"]:
            print(s["wave"],s["agent_name"],s["scope"],s["title"],s["status"])
        print("OLD_RECEIPT_PRESERVED; CUSTOMER_NO_RELEASE; ZERO_NEW_DAHL_CALLS")


if __name__=="__main__":
    main()
