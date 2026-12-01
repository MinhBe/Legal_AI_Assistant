"""Polish responsive management layout; use AG-UI event stream for active cases."""
from pathlib import Path
base=Path("backend/app/legal_b")
p=base/"local_v55_management.js"
s=p.read_text(encoding="utf-8")
def one(a,b):
    global s
    assert s.count(a)==1,a[:100]
    s=s.replace(a,b,1)
one("let mgSelected={},mgFilters={},mgAgentTab='info',mgCaseTab='tasks',mgChatCase=null;","let mgSelected={},mgFilters={},mgAgentTab='info',mgCaseTab='tasks',mgChatCase=null;\nlet mgStreamAbort=null,mgStreamKey=null;")
one(" mgGeneration++;clearInterval(mgTimer);mgTimer=null;"," mgGeneration++;mgStreamAbort?.abort();mgStreamAbort=null;mgStreamKey=null;clearInterval(mgTimer);mgTimer=null;")
one("['Sẵn sàng',count('IDLE'),'check'],['Đang tắt',count('OFF'),'stop']]:","['Sẵn sàng',count('IDLE'),'check'],['Chưa phân công',count('POOL'),'users'],['Đang tắt',count('OFF'),'stop']]:")
one("mgGroup('',mgEl('strong',assistant.name),mgSub('Orchestrator · Dahl'))","mgGroup('mg-info',mgEl('strong',assistant.name),mgSub('Orchestrator · Dahl'))")
one(" chat.append(transcript);\n const locked="," chat.append(transcript);\n requestAnimationFrame(()=>{if(transcript.isConnected)transcript.scrollTop=transcript.scrollHeight});\n const locked=")
one("  const signature=JSON.stringify([data.agents,data.lawyers,data.cases,full,page,mgSelected[page],mgChatCase]);","  mgEnsureStream(host,generation,full);\n  const signature=JSON.stringify([data.agents,data.lawyers,data.cases,full,page,mgSelected[page],mgChatCase]);")
s+=r'''
function mgEnsureStream(host,generation,full){
 const active=full?.run&&['QUEUED','RUNNING'].includes(full.status);
 const key=active?full.id+':'+full.run.id:null;
 if(key===mgStreamKey)return;
 mgStreamAbort?.abort();mgStreamAbort=null;mgStreamKey=key;
 if(!key)return;
 const abort=new AbortController();mgStreamAbort=abort;
 const watch=async()=>{
  let cursor=full.cursor||0;
  while(!abort.signal.aborted&&generation===mgGeneration){
   try{
    const response=await demoFetch('/api/desk-stream/'+full.id+'?after='+cursor,{signal:abort.signal});
    if(!response.ok||!response.body)break;
    const reader=response.body.getReader(),decoder=new TextDecoder();let buf='';
    for(;;){
     const {value,done}=await reader.read();if(done)break;
     if(abort.signal.aborted||generation!==mgGeneration){await reader.cancel();return}
     buf+=decoder.decode(value,{stream:true});let i,changed=false;
     while((i=buf.indexOf('\n\n'))>=0){
      const part=buf.slice(0,i);buf=buf.slice(i+2);
      const seq=Number((part.match(/^id: (\d+)$/m)||[])[1]);
      if(seq>cursor&&part.includes('data: ')){cursor=seq;changed=true}
     }
     if(changed)await mgLoad(host,generation);
    }
   }catch(e){if(abort.signal.aborted)return;break}
  }
  if(mgStreamAbort===abort){mgStreamAbort=null;mgStreamKey=null}
 };
 watch().catch(()=>{if(mgStreamAbort===abort){mgStreamAbort=null;mgStreamKey=null}})
}
'''
p.write_text(s,encoding="utf-8")
p=base/"local_v55_management.css"
s=p.read_text(encoding="utf-8")
s+='''
.mg-chip{flex:0 0 auto}
.mg-row .mg-info{display:grid;gap:3px}
.mg-stats:has(> :nth-child(5)){grid-template-columns:repeat(5,minmax(0,1fr))}
@media(max-width:1320px){.mg-stats:has(> :nth-child(5)){grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:840px){
 .mg-stats:has(> :nth-child(5)){grid-template-columns:repeat(2,minmax(0,1fr))}
 .mg-chat-layout>.mg-card:first-child{display:flex;flex-direction:column;height:calc(100dvh - 225px);min-height:390px;gap:9px}
 .mg-chat-layout>.mg-card:first-child>.field{margin:0}
 .mg-chat-layout>.mg-card:first-child>.mg-chat{flex:1;min-height:80px;max-height:none;overflow-y:auto}
 .mg-chat-layout>.mg-card:first-child>.mg-compose{flex:none;margin-top:0}
 .mg-chat-layout>.mg-card:first-child>.mg-sub{margin:0;font-size:11px}
 .mg-chat-layout>.mg-card:nth-child(2){display:none}
 .mg-head .action-button{white-space:nowrap;padding:10px 12px}
 .mg-head .action-button .icon{width:16px;height:16px}
}
'''
p.write_text(s,encoding="utf-8")
print("RESPONSIVE_AND_AGUI_EVENT_PATCH_OK")
