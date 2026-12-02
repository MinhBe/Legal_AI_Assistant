/* V5.5 AI Usage: authoritative receipt data only, never synthetic values. */
let usageGeneration=0,usageFilters={days:'0',agent:'',model:'',owner:'',case_id:''},usageGroup='agent',usageOffset=0;
const usageN=v=>v===null||v===undefined?'N/A':Number(v).toLocaleString('vi-VN');
const usageMoney=v=>v===null||v===undefined?'N/A':'$'+Number(v).toFixed(6);
const usagePct=v=>v===null||v===undefined?'N/A':(100*v).toFixed(1)+'%';
const usageTime=v=>v?new Date(v).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour:'2-digit',minute:'2-digit',second:'2-digit',day:'2-digit',month:'2-digit',year:'2-digit'}):'N/A';
const usageState={RETURNED:'Có kết quả',FAILED:'Lỗi',UNKNOWN:'Chưa rõ',ATTEMPT_UNVERIFIED:'Thiếu receipt',PENDING_OR_UNKNOWN:'Đã gửi / chưa có kết quả',HIT:'Cache hit',NO_READ:'Không đọc cache'};
function usageStop(){usageGeneration++}
async function usageGet(path){
 const r=await demoFetch('/api/usage/'+path),d=await r.json();if(!r.ok)throw Error(d.detail||'Không đọc được thống kê');return d
}
function usageTable(headers,rows,cls=''){
 const t=mgEl('table',undefined,'usage-table '+cls),head=mgEl('thead'),tr=mgEl('tr'),body=mgEl('tbody');
 for(const h of headers)tr.append(mgEl('th',h));head.append(tr);t.append(head,body);
 for(const row of rows){
  const line=mgEl('tr');
  for(const v of row){const cell=mgEl('td');if(v instanceof Node)cell.append(v);else cell.textContent=String(v??'N/A');line.append(cell)}
  body.append(line)
 }
 return mgGroup('usage-scroll',t)
}
function usageMetric(v,measured,total,format=usageN){
 return mgGroup('usage-metric',mgEl('strong',format(v)),mgSub(measured+'/'+total+' có số liệu'))
}
function usageRender(host){
 const gen=++usageGeneration,dev=demoId==='dev';
 if(!['admin','dev'].includes(demoId)){host.replaceChildren(mgEmpty('Không có quyền xem thống kê'));return}
 const shell=mgGroup('mg-shell');shell.dataset.usagePage='1';host.replaceChildren(shell);
 const refresh=()=>usageRender(host);
 shell.append(mgHead('Thống kê AI','Token, chi phí, cache và từng lượt gọi model.','bars',mgButton('Làm mới',refresh,false,'refresh')));
 const filters=mgGroup('mg-filter'),content=mgGroup('mg-stack',mgSub('Đang đọc PostgreSQL…'));
 shell.append(filters,content);
 const live=()=>gen===usageGeneration&&shell.isConnected&&['admin_usage','dev_usage'].includes(currentPage);
 usageGet('overview?'+new URLSearchParams({...usageFilters,offset:String(usageOffset),limit:'40'})).then(d=>{
  if(!live())return;
  const s=d.summary,fn=d.filters;
  const select=(label,key,items)=>{const el=mgSelect(items,usageFilters[key],label);el.onchange=()=>{usageFilters[key]=el.value;usageOffset=0;refresh()};return el};
  filters.append(select('Khoảng thời gian','days',[['0','Toàn bộ'],['1','24 giờ'],['7','7 ngày'],['30','30 ngày'],['90','90 ngày']]),
   select('Agent','agent',[['','Tất cả Agent'],...Object.entries(fn.agents).map(([id,name])=>[id,/^assistant-(?:[abc]|admin)$/i.test(id)?staffIdentityLabel(id):name])]),
   select('Model','model',[['','Mọi model'],...fn.models.map(m=>[m,m])]),
   select('Luật sư','owner',[['','Mọi luật sư'],...fn.owners.map(o=>[o,lawyerLabel(o)])]),
   select('Hồ sơ','case_id',[['','Mọi hồ sơ'],...Object.entries(fn.cases||{})]),
   mgButton('Bỏ lọc',()=>{usageFilters={days:'0',agent:'',model:'',owner:'',case_id:''};usageOffset=0;refresh()}));
  content.replaceChildren();
  content.append(mgStats([['Lượt gọi / thử',usageN(s.attempts),'activity'],['Input tokens',usageN(s.input_tokens),'file'],['Output tokens',usageN(s.output_tokens),'file'],['Chi phí ước tính',usageMoney(s.estimated_usd),'bars']]));
  content.append(mgRow(mgSub('Usage coverage: '+s.usage_measured+'/'+s.attempts+' · '+usagePct(s.usage_coverage)),
      mgSub('Chi phí thực tế: '+usageMoney(s.actual_usd)),mgSub('Latency TB: '+(s.latency_avg_ms==null?'N/A':(s.latency_avg_ms/1000).toFixed(2)+' s'))));
  const rowsHost=mgGroup('mg-stack');
  const groups=[['agent','Agent'],['model','Model'],['owner','Luật sư'],['customer','Khách hàng'],['case','Hồ sơ'],['request','Tin nhắn / yêu cầu']];
  function displayName(k,key){
   if(k==='agent')return /^assistant-(?:[abc]|admin)$/i.test(key)?staffIdentityLabel(key):fn.agents[key]||key;
   if(k==='owner')return key==='unknown'?'Chưa rõ':lawyerLabel(key);
   if(k==='customer')return key==='unknown'?'Chưa rõ':mgCustomer(key);
   if(k==='case')return fn.cases?.[key]||key;
   return key==='unknown'?'Chưa rõ':key
  }
  function drawGroup(){
   const rows=d['by_'+usageGroup]||[];
   const max=Math.max(1,...rows.map(x=>x.total_tokens||0));
   const rendered=rows.map(x=>{
    const label=displayName(usageGroup,x.key),name=mgGroup('usage-name',mgEl('strong',label),mgSub(usageGroup==='agent'&&!/^assistant-(?:[abc]|admin)$/i.test(x.key)?x.key:''));
    const bar=mgGroup('usage-bar',mgEl('span',undefined,'usage-bar-in'),mgEl('span',undefined,'usage-bar-out'));
    if(x.input_tokens!=null)bar.children[0].style.width=(100*x.input_tokens/max)+'%';
    if(x.output_tokens!=null)bar.children[1].style.width=(100*x.output_tokens/max)+'%';
    name.append(bar);
    return [name,usageN(x.attempts),usageMetric(x.input_tokens,x.known.input_tokens,x.attempts),usageMetric(x.output_tokens,x.known.output_tokens,x.attempts),
      usageN(x.total_tokens),usageMetric(x.cache_read_tokens,x.cache_measured,x.attempts),usageMetric(x.cache_write_tokens,x.cache_write_measured,x.attempts),usageMetric(x.request_hit_rate,x.cache_measured,x.attempts,usagePct),
      usageMetric(x.estimated_usd,x.known.estimated_usd,x.attempts,usageMoney)]
   });
   rowsHost.replaceChildren(usageTable(['Đối tượng','Lượt','Input','Output','Total','Read','Write','Hit rate','Ước tính USD'],rendered),
      mgRow(mgSub('Input / Output'),mgSub('N/A = chưa có dữ liệu, không phải 0')))
  }
  content.append(mgCard('Phân tích sử dụng',mgTabs(groups,usageGroup,k=>{usageGroup=k;refresh()}),rowsHost));drawGroup();
  const bench=d.benchmark;
  if(bench?.reports?.length){
   const m=bench.summary;
   const b=mgCard('Cache Benchmark · Dahl',mgSub('Thử nghiệm riêng, không cộng vào thống kê Agent. Toàn bộ benchmark đã nhập, không áp dụng bộ lọc ở trên.'),
    mgStats([['Request thử nghiệm',usageN(m.attempts),'activity'],['Cache read',usageN(m.cache_read_tokens),'layers'],['Cache write',usageN(m.cache_write_tokens),'file'],['Hit rate (đã đo)',usagePct(m.request_hit_rate),'bars']]),
    mgSub('Read: '+m.cache_measured+'/'+m.attempts+' lượt · Hit '+m.cache_hits+' · Read = 0 '+m.cache_no_reads+' · N/A '+m.cache_unknown),
    mgSub('Write: '+m.cache_write_measured+'/'+m.attempts+' lượt · Ghi cache '+m.cache_write_requests+' lượt'),
    mgSub('Tổng token báo cáo: '+usageN(m.total_tokens)+' · Delta số dư quan sát: '+usageN(bench.observed_balance_delta)+' · Ước tính: '+usageMoney(m.estimated_usd)),
    usageTable(['Model','Lượt','Read','Write','Hit rate','Read coverage','Write coverage'],bench.by_model.map(x=>[x.key,x.attempts,usageN(x.cache_read_tokens),usageN(x.cache_write_tokens),usagePct(x.request_hit_rate),x.cache_measured+'/'+x.attempts,x.cache_write_measured+'/'+x.attempts])),
    mgSub('Không có metadata không đồng nghĩa cache miss. Delta số dư là quan sát ở tài khoản dùng thử, không phải hóa đơn.'));
   b.dataset.cacheBenchmark='1';
   const trace=mgEl('details',undefined,'mg-detail');trace.append(mgEl('summary','Chi tiết '+m.attempts+' request benchmark'));
   trace.append(usageTable(['Request','Endpoint','Input','Output','Read','Write','Cache hit','Token trừ quan sát','Latency'],bench.calls.map(r=>[r.name,r.endpoint,usageN(r.input_tokens),usageN(r.output_tokens),usageN(r.cache_read_tokens),usageN(r.cache_write_tokens),usageState[r.cache_status]||'N/A',usageN(r.balance_delta),r.elapsed_ms==null?'N/A':(r.elapsed_ms/1000).toFixed(3)+' s']),'usage-benchmark-calls'));
   if(dev){const raw=mgEl('details',undefined,'mg-detail');raw.append(mgEl('summary','Usage fields và nguồn báo cáo đã lưu'),mgEl('pre',JSON.stringify({reports:bench.reports,calls:bench.calls},null,2),'audit-json'));trace.append(raw)}
   b.append(trace);content.append(b)
  }
  const chart=mgGroup('mg-stack');
  const top=Math.max(1,...d.daily.map(x=>x.total_tokens||0));
  for(const day of d.daily){
   const b=mgGroup('usage-bar',mgEl('span',undefined,'usage-bar-in'),mgEl('span',undefined,'usage-bar-out'));
   b.children[0].style.width=100*(day.input_tokens||0)/top+'%';b.children[1].style.width=100*(day.output_tokens||0)/top+'%';
   chart.append(mgGroup('usage-day',mgSub(day.date),b,mgEl('strong',usageN(day.total_tokens))))
  }
  content.append(mgCard('Token theo ngày · UTC+7',d.daily.length?chart:mgEmpty('Chưa có số liệu')));
  const detail=mgCard('Chi tiết request',mgEmpty('Chọn một request để xem số liệu kỹ thuật.'));
  async function show(row){
   if(!dev)return;
   detail.replaceChildren(mgSub('Đang tải…'));
   try{
    const x=await usageGet('calls/'+encodeURIComponent(row.id));if(!live())return;
    detail.replaceChildren(mgBetween(mgEl('h2','Chi tiết request'),mgSub(usageState[x.status]||x.status)),
     mgSub(x.id+' · '+(x.model||'N/A')+' · '+usageTime(x.at)),
     mgLine('Agent / Luật sư',displayName('agent',x.actor)+' · '+(x.owner?lawyerLabel(x.owner):'N/A')),
     mgLine('Hồ sơ / bước', [x.case_code,x.stage,x.step_id].filter(Boolean).join(' · ')),
     mgStats([['Input',usageN(x.input_tokens),'file'],['Output',usageN(x.output_tokens),'file'],['Reasoning (trong output)',usageN(x.reasoning_tokens),'bot']]),
     mgLine('Prompt cache',usageState[x.cache_status]||'N/A'),
     mgLine('Cache read / write',usageN(x.cache_read_tokens)+' / '+usageN(x.cache_write_tokens)),
     mgLine('Trường provider read / write', (x.cache_read_fields||[]).join(', ')+' / '+(x.cache_write_fields||[]).join(', ')),
     mgLine('Cảnh báo dữ liệu', (x.issues||[]).join(', ')||'Không phát hiện mâu thuẫn'),
     mgLine('Input không đọc cache',usageN(x.uncached_input_tokens)),
     mgLine('Chi phí ước tính / thực tế',usageMoney(x.estimated_usd)+' / '+usageMoney(x.actual_usd)),
     mgLine('Latency / HTTP', (x.elapsed_ms==null?'N/A':(x.elapsed_ms/1000).toFixed(3)+' s')+' / '+usageN(x.http_status)),
     mgLine('Finish reason / lỗi', [x.finish_reason,x.error_code].filter(Boolean).join(' · ')||'N/A'),
     mgSub('Receipt '+(x.receipt_id||'N/A')+' · '+(x.historical?'Nhập từ lịch sử':'Audit trực tiếp')));
    const raw=mgEl('details',undefined,'mg-detail');raw.append(mgEl('summary','Usage gốc, prefix hash và ID truy vết'),mgEl('pre',JSON.stringify(x,null,2),'audit-json'));detail.append(raw);
    if(x.start_seq||x.end_seq)detail.append(mgButton('Mở Audit Trail',()=>{auditFilter={category:'',actor:'',q:'',case_id:'',run_id:'',subject_id:x.id,request_id:''};auditCursor=0;auditStack=[];mgGo('dev_audit')},false,'list'));
    if(innerWidth<=840)detail.scrollIntoView({block:'start',behavior:'smooth'})
   }catch(e){if(live())detail.replaceChildren(mgEmpty(e.message))}
  }
  const callRows=d.calls.map(r=>[
   mgGroup('usage-name',mgEl('strong',displayName('agent',r.actor)),mgSub(r.case_code||r.stage||'Không có hồ sơ')),
   mgGroup('usage-name',mgEl('strong',r.model||'N/A'),mgSub(usageTime(r.at))),
   usageN(r.input_tokens),usageN(r.output_tokens),usageN(r.total_tokens),usageN(r.cache_read_tokens),usageN(r.cache_write_tokens),
   mgSub(usageState[r.cache_status]||'N/A'),usageMoney(r.estimated_usd),r.elapsed_ms==null?'N/A':(r.elapsed_ms/1000).toFixed(2)+' s',
   mgSub(usageState[r.status]||r.status),dev?mgButton('Chi tiết',()=>show(r)):mgSub(r.historical?'Lịch sử':'Live')]);
  const prev=mgButton('Trang trước',()=>{usageOffset=Math.max(0,usageOffset-40);refresh()});prev.disabled=usageOffset===0;
  const next=mgButton('Trang sau',()=>{usageOffset=d.next_offset;refresh()});next.disabled=d.next_offset===null;
  content.append(mgCard('Từng lượt gọi model',callRows.length?usageTable(['Agent','Model / thời gian','In','Out','Total','Read','Write','Cache hit','USD ước tính','Latency','Trạng thái',''],callRows,'usage-calls'):mgEmpty('Chưa có lượt gọi'),mgRow(prev,next,mgSub('Hiển thị '+d.calls.length+' lượt'))));
  if(dev)content.append(detail);
  const pricing=d.pricing.map(p=>{
   const link=mgEl('a','Nguồn giá');link.href=p.source;link.target='_blank';link.rel='noopener noreferrer';
   return [p.provider,'Tất cả model','$'+p.usd_per_million.toFixed(2)+' / 1M','N/A','N/A',p.effective_from,link]
  });
  content.append(mgCard('Bảng giá provider',usageTable(['Provider','Model','In + Out','Cache read','Cache write','Hiệu lực','Nguồn'],pricing),
    mgSub('Ước tính theo giá công khai và token đo được, không phải hóa đơn hoặc số tiền trừ thực tế.')),
    mgSub('Dữ liệu từ receipt còn lưu và Audit Trail. Tài khoản demo, chưa phải SSO.'));
 }).catch(e=>{if(live())content.replaceChildren(mgEmpty(e.message))});
}
