/* Stable entity tags, keyboard-accessible autocomplete. No authorization in UI. */
const tagFold=s=>String(s??'').normalize('NFD').replace(/\p{Diacritic}/gu,'').replace(/đ/gi,'d').toLocaleLowerCase('vi').trim();
const lawyerName=c=>demoAccounts['lawyer-'+String(c).toLowerCase()]?.name||String(c);
const lawyerLabel=c=>demoAccount.role==='customer'?'Bộ phận tư vấn':c==='POOL'?'Chưa phân công':c==='ADMIN'?'Quản lý':demoAccounts['lawyer-'+String(c).toLowerCase()]?'Luật sư '+lawyerName(c):'Chưa rõ';
function staffIdentityLabel(id){
 const s=String(id??'');
 const lawyer=/^lawyer-([abc])$/i.exec(s);
 if(lawyer)return lawyerLabel(lawyer[1].toUpperCase());
 const assistant=/^assistant-([abc])$/i.exec(s);
 if(assistant)return demoAccount.role==='customer'?'Bộ phận tư vấn':'Trợ lý '+lawyerName(assistant[1].toUpperCase());
 if(s==='assistant-admin')return 'Trợ lý Quản lý';
 if(s.toLowerCase()==='admin')return demoAccounts.admin.name;
 if(s==='dev')return demoAccounts.dev.name;
 return s
}
function tagLawyers(ids=['A','B','C']){return ids.filter(c=>['A','B','C'].includes(c)).map(c=>({kind:'lawyer',id:c,label:lawyerLabel(c),search:lawyerLabel(c),icon:'user'}))}
function tagCustomers(ids=['customer-x','customer-y','customer-z']){return ids.map(id=>({kind:'customer',id,label:mgCustomer(id),search:'Khách hàng '+id.slice(-1).toUpperCase()+' '+mgCustomer(id)+' '+id,icon:'users'}))}
function tagAgents(agents){return agents.map(a=>({kind:'agent',id:a.id,label:a.name,search:a.name+' '+a.id,icon:'bot'}))}
function tagCases(cases){return cases.map(c=>({kind:'case',id:c.id,label:c.case_code,search:c.case_code+' '+c.id,icon:'folder'}))}
function tagMatch(option,q){const n=tagFold(q);return n&&tagFold([option.label,option.description,option.search].filter(Boolean).join(' ')).includes(n)}
function tagFilter(state,fields){return Object.entries(state.tags||{}).every(([k,id])=>!id||(Array.isArray(fields[k])?fields[k].includes(id):fields[k]===id))}
function tagSearch(state,options,placeholder,changed,submitted=null){
 state.tags||={};state.query||='';
 const root=mgGroup('tag-search'),chips=mgGroup('tag-chips'),input=mgSearch(state.query,placeholder),menu=mgGroup('tag-menu');
 menu.hidden=true;menu.setAttribute('role','listbox');menu.id='tags-'+crypto.randomUUID();
 input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls',menu.id);input.setAttribute('aria-expanded','false');
 root.append(chips,input,menu);let suggestions=[],active=0;
 function close(){menu.hidden=true;input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant')}
 function paintChips(){
  chips.replaceChildren();
  for(const [kind,id] of Object.entries(state.tags)){
   if(!id)continue;
   const opt=options.find(o=>o.kind===kind&&o.id===id);
   const b=mgEl('button',undefined,'tag-pill');b.type='button';b.dataset.tagKind=kind;b.dataset.tagId=id;
   const label=opt?.label||(kind==='lawyer'?lawyerLabel(id):id);
   b.append(mgEl('span',label),mgIcon('x'));b.setAttribute('aria-label','Bỏ '+label);b.title=opt?.description||label;
   b.onclick=()=>{delete state.tags[kind];paintChips();changed();input.focus()};chips.append(b)
  }
  chips.hidden=!chips.children.length
 }
 function select(o){if(!o)return;state.tags[o.kind]=o.id;state.query='';input.value='';paintChips();close();changed();input.focus()}
 function highlight(){for(const [i,b] of [...menu.children].entries()){b.classList.toggle('active',i===active);b.setAttribute('aria-selected',String(i===active))}if(menu.children[active])input.setAttribute('aria-activedescendant',menu.children[active].id)}
 function suggest(){
  suggestions=options.filter(o=>state.tags[o.kind]!==o.id&&tagMatch(o,input.value)).slice(0,10);
  menu.replaceChildren();active=0;
  if(!suggestions.length){close();return}
  for(const [i,o] of suggestions.entries()){
   const b=mgEl('button',undefined,'tag-option');b.type='button';b.id=menu.id+'-'+i;b.setAttribute('role','option');b.dataset.suggestKind=o.kind;b.dataset.suggestId=o.id;
   b.append(mgIcon(o.icon||'search'),mgGroup('mg-info',mgEl('strong',o.label),o.description?mgSub(o.description):null));
   b.onpointerdown=e=>e.preventDefault();b.onclick=()=>select(o);menu.append(b)
  }
  menu.hidden=false;input.setAttribute('aria-expanded','true');highlight()
 }
 input.oninput=()=>{state.query=input.value;changed(false);suggest()};
 input.onfocus=suggest;
 input.onblur=close;
 input.onkeydown=e=>{
  if(e.isComposing)return;
  if(!menu.hidden){
   if(e.key==='Escape'){e.preventDefault();close();return}
   if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();active=(active+(e.key==='ArrowDown'?1:-1)+suggestions.length)%suggestions.length;highlight();return}
   if(e.key==='Tab'&&!e.shiftKey||e.key==='Enter'){e.preventDefault();select(suggestions[active]);return}
  }
  if(e.key==='Backspace'&&!input.value){const keys=Object.keys(state.tags);if(keys.length){e.preventDefault();delete state.tags[keys.at(-1)];paintChips();changed();return}}
  if(e.key==='Enter'&&submitted){e.preventDefault();submitted()}
 };
 paintChips();return root
}

/* Customer slash commands: compact tool picker, no staff directory. */
const slashCommands=[{id:'luatsu',label:'/luatsu',description:'Chuyển câu hỏi cho luật sư',icon:'scale'}];
let routeSelected=null,routeMenu=null,routeTrigger=null,routeOptions=[],routeActive=0,routeDismissed=null;
function routeParse(input){
 if(input.selectionStart!==input.selectionEnd)return null;
 const before=input.value.slice(0,input.selectionStart),m=before.match(/(?:^|\s)(\/[a-z]*)$/i);
 if(!m)return null;
 const raw=m[1],end=input.selectionStart;
 if(/^[\w/]/.test(input.value.slice(end)))return null;
 return {start:end-raw.length,end,query:raw.slice(1).toLowerCase(),raw}
}
function routeClose(){
 if(!routeMenu)return;
 routeMenu.hidden=true;routeTrigger=null;
 const input=$('messageInput');
 input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant')
}
function routeReset(){routeSelected=null;routeDismissed=null;routeClose()}
function routeHighlight(){
 if(!routeMenu)return;
 for(const [i,b] of [...routeMenu.children].entries()){b.classList.toggle('active',i===routeActive);b.setAttribute('aria-selected',String(i===routeActive))}
 const b=routeMenu.children[routeActive];if(b)$('messageInput').setAttribute('aria-activedescendant',b.id)
}
function routeChoose(command){
 if(!routeTrigger)return;
 const input=$('messageInput'),t=routeTrigger,tail=input.value.slice(t.end);
 input.value=input.value.slice(0,t.start)+command.label+(tail&&!/^\s/.test(tail)?' ':'')+tail;
 const cursor=t.start+command.label.length;
 input.setSelectionRange(cursor,cursor);routeDismissed=input.value;routeClose();resizeInput();input.focus()
}
function routeSuggest(){
 if(!routeMenu)return;
 const input=$('messageInput');
 if(demoAccount.role!=='customer'||$('chatShell').classList.contains('hide')||routeDismissed===input.value){routeClose();return}
 const t=routeParse(input);if(!t){routeClose();return}
 routeOptions=slashCommands.filter(c=>c.id.startsWith(t.query));
 if(!routeOptions.length){routeClose();return}
 routeTrigger=t;routeActive=0;routeMenu.replaceChildren();
 for(const c of routeOptions){
  const b=mgEl('button',undefined,'tag-option slash-command-option');b.type='button';b.id='slash-option-'+c.id;b.dataset.slashCommand=c.id;b.setAttribute('role','option');
  b.append(mgIcon(c.icon),mgEl('strong',c.label),mgEl('span',c.description,'slash-command-description'));
  b.onpointerdown=e=>e.preventDefault();b.onclick=()=>routeChoose(c);routeMenu.append(b)
 }
 routeMenu.hidden=false;input.setAttribute('aria-expanded','true');routeHighlight()
}
function routeKey(e){
 if(e.isComposing||!routeMenu||routeMenu.hidden)return false;
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();routeDismissed=$('messageInput').value;routeClose();return true}
 if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();routeActive=(routeActive+(e.key==='ArrowDown'?1:-1)+routeOptions.length)%routeOptions.length;routeHighlight();return true}
 if((e.key==='Tab'&&!e.shiftKey)||(e.key==='Enter'&&!e.shiftKey&&routeTrigger?.query!==routeOptions[routeActive]?.id)){
  e.preventDefault();routeChoose(routeOptions[routeActive]);return true
 }
 return false
}
function routeReady(){
 if(demoAccount.role!=='customer')return true;
 const input=$('messageInput'),raw=input.value.trim(),m=raw.match(/(?:^|\s)\/luatsu(?=\s|$)/i);
 if(!m){
  const t=routeParse(input);
  if(t&&slashCommands.some(c=>c.id.startsWith(t.query))){routeDismissed=null;routeSuggest();return false}
  routeReset();return true
 }
 const before=raw.slice(0,m.index).trim(),after=raw.slice(m.index+m[0].length).trim();
 if(before&&after){showToast('Đặt /luatsu ở đầu hoặc cuối câu hỏi.');return false}
 let question=before||after;
 if(!question){
  const last=[...sessionMessages].reverse().find(x=>x.who==='user');
  if(last?.routeLawyer==='POOL'){showToast('Câu hỏi này đã được chuyển tiếp.');return false}
  question=last?.text||'';
 }
 if(!question||/^[ABC]$/i.test(question)||/(?:^|\s)\/luatsu(?=\s|$)/i.test(question)){showToast('Nhập câu hỏi cần chuyển tư vấn.');return false}
 routeSelected='POOL';input.value=question;routeClose();resizeInput();return true
}
function routeInit(){
 if(demoAccount.role!=='customer')return;
 const input=$('messageInput'),parent=$('composer').parentElement;
 routeMenu=mgGroup('tag-menu route-menu slash-command-menu');routeMenu.id='slash-command-menu';routeMenu.hidden=true;routeMenu.setAttribute('role','listbox');routeMenu.setAttribute('aria-label','Lệnh chat');
 parent.append(routeMenu);
 input.setAttribute('aria-controls',routeMenu.id);input.setAttribute('aria-expanded','false');input.setAttribute('aria-autocomplete','list');
 const originalKey=input.onkeydown;
 input.onkeydown=e=>{if(routeKey(e))return;if(originalKey)originalKey.call(input,e)};
 input.addEventListener('input',()=>{routeDismissed=null;routeSuggest()});
 input.addEventListener('click',routeSuggest);
 input.addEventListener('compositionend',routeSuggest);
 document.addEventListener('pointerdown',e=>{if(!routeMenu.contains(e.target)&&e.target!==input)routeClose()});
 input.addEventListener('blur',()=>routeClose())
}
