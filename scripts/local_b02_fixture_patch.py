"""Explicit no-model fixture path for the local case desk. Never used as Dahl fallback."""
from pathlib import Path
import ast
p=Path("backend/app/legal_b/local_case_desk.py")
s=p.read_text(encoding="utf-8")
def one(a,b):
    global s
    assert s.count(a)==1,a[:120]
    s=s.replace(a,b,1)
one('    synthetic_confirmed:bool=False\nclass Decision', '    synthetic_confirmed:bool=False\n    mode:Literal["dahl","fixture"]="dahl"\nclass Decision')
one('        if not dahl.info()["configured"]:raise ValueError("Dahl not configured")','        if d.mode=="dahl" and not dahl.info()["configured"]:raise ValueError("Dahl not configured")')
one('fp=hash_of([ids,d.instruction])','fp=hash_of([ids,d.instruction,d.mode])')
one('r=dict(id=rid,request_id=d.request_id,request_hash=fp,status="QUEUED",agents=ids,epochs=epochs,profiles=profiles,','r=dict(id=rid,request_id=d.request_id,request_hash=fp,status="QUEUED",mode=d.mode,agents=ids,epochs=epochs,profiles=profiles,')
one('n+=sum(1 for x in r["steps"] if x["agent"]==aid and x["status"]!="QUEUED")','n+=sum(1 for x in r["steps"] if r.get("mode","dahl")=="dahl" and x["agent"]==aid and x["status"]!="QUEUED")')
one('if self.units(aid)+(2 if aid==ids[0] else 1)>b["budget"]:', 'if d.mode=="dahl" and self.units(aid)+(2 if aid==ids[0] else 1)>b["budget"]:')
one('                receipt=dahl.call_dahl(model,messages,max_tokens={"PLAN":700,"EXECUTE":1100,"REVIEW":800,"SYNTHESIZE":1100}[step["stage"]])',
'''                if r.get("mode","dahl")=="fixture":
                    time.sleep(.65)
                    # Deliberately deterministic output; no simulated provider tokens.
                    label="[FIXTURE - không gọi mô hình] "
                    outputs={
                        "PLAN":"Thu thập thông tin còn thiếu. Agent thực thi lập danh sách dữ kiện; Agent kiểm tra xác nhận các giả định và nguồn chưa có.",
                        "EXECUTE":"Bản nháp: cần xác định loại hồ sơ, thời điểm sự việc, nội dung yêu cầu, tài liệu liên quan và văn bản áp dụng. Chưa đủ căn cứ kết luận.",
                        "REVIEW":"Nhận xét: bản nháp chưa có tài liệu gốc và nguồn luật. Không được suy ra điều luật hoặc quyền lợi cụ thể. Trả lại Agent lập kế hoạch để tổng hợp.",
                        "SYNTHESIZE":"Cần cung cấp hồ sơ, mốc thời gian và nội dung yêu cầu cụ thể. Chưa có nguồn luật đã duyệt để kết luận. Đây chỉ là kết quả kiểm thử quy trình."
                    }
                    receipt=dict(id=uuid4().hex,provider="fixture",model="deterministic-test",output=label+outputs[step["stage"]],
                      elapsed_ms=None,prompt_tokens=None,output_tokens=None,total_tokens=None,provider_cost=None,ttft_ms=None,
                      finish_reason="stop",review_required=True,legal_authority=False,requests=0,at=time.time())
                else:
                    receipt=dahl.call_dahl(model,messages,max_tokens={"PLAN":700,"EXECUTE":1100,"REVIEW":800,"SYNTHESIZE":1100}[step["stage"]])''')
one('r["artifact"]={"id":uuid4().hex,"reply":"[Kết quả thử nghiệm, chưa đối chiếu văn bản pháp luật]\\n"+receipt["output"]}',
    'r["artifact"]={"id":uuid4().hex,"reply":"[Kết quả kiểm thử fixture, không phải AI]\\n"+receipt["output"] if r.get("mode")=="fixture" else "[Kết quả thử nghiệm, chưa đối chiếu văn bản pháp luật]\\n"+receipt["output"]}')
one('if not r or r["id"]!=d.run_id or r["status"] not in {"WAITING_APPROVAL","RELEASED"}:raise ValueError("No completed draft")',
    'if not r or r["id"]!=d.run_id or r["status"] not in {"WAITING_APPROVAL","RELEASED"}:raise ValueError("No completed draft")\n            if r.get("mode")=="fixture":raise ValueError("Fixture has no AI contextual suggestions")')
ast.parse(s);p.write_text(s,encoding="utf-8")
p=Path("backend/app/legal_b/local_v55_case_desk.js")
s=p.read_text(encoding="utf-8")
one("const [consent,check]=wfCheck('Tôi xác nhận câu hỏi và yêu cầu chỉ là dữ liệu demo hư cấu; cho phép gửi đến Dahl.');",
"""const mode=wfSelect([['dahl','Dahl - AI thật'],['fixture','Fixture - chỉ kiểm tra quy trình, không gọi AI']],'dahl');
 mode.id='deskMode';
 const [consent,check]=wfCheck('Tôi xác nhận đây là dữ liệu demo hư cấu. Chế độ Dahl sẽ gửi dữ liệu mẫu đến nhà cung cấp; fixture không gọi AI.');""")
one("card.append(g,wfField('Yêu cầu điều phối',inst),consent,wfButton(","card.append(g,wfField('Yêu cầu điều phối',inst),wfField('Chế độ chạy',mode),consent,wfButton(")
one("request_id:request,synthetic_confirmed:true}","request_id:request,synthetic_confirmed:true,mode:mode.value}")
one("deskStatus(c),wfTag('Dahl')","deskStatus(c),wfTag(r.mode==='fixture'?'FIXTURE - không gọi AI':'Dahl')")
one("if(step.receipt)d.append(wfEl('p',step.receipt.elapsed_ms+' ms','role-muted'));","if(step.receipt)d.append(wfEl('p',step.receipt.elapsed_ms==null?'Không gọi model':step.receipt.elapsed_ms+' ms','role-muted'));")
one("   const output=wfEl('div'),[consent,check]=wfCheck(","   if(r.mode!=='fixture'){\n   const output=wfEl('div'),[consent,check]=wfCheck(")
one("   }),output)\n  }\n  host.append(a)","   }),output)\n   }\n  }\n  host.append(a)")
p.write_text(s,encoding="utf-8")
print("EXPLICIT_FIXTURE_MODE_OK")
