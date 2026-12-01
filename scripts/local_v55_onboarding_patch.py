"""Adjust local V5.5 onboarding without changing its original asset or CSS."""
from pathlib import Path
import ast
p=Path("backend/app/legal_b/local_v55.py")
s=p.read_text(encoding="utf-8")
def one(a,b):
 global s
 if s.count(a)!=1:raise RuntimeError("Unexpected seam: "+a[:100])
 s=s.replace(a,b,1)

start=s.index("function demoIdentityChoices(){")
end=s.index("function demoFetch(",start)
s=s[:start]+r"""
let demoPendingId=null;
function demoFeatureOptions(){
 return prefs.role==='customer'?features:(rolePages[prefs.role]||[]).filter(x=>x.id!=='system_flow');
}
function demoSelectRole(role){
 if(!roles.some(r=>r.id===role))return;
 if(prefs.role!==role){prefs.role=role;prefs.features=[];demoPendingId=null}
 setStep('role');
}
function demoIdentityChoices(){
 const ids=Object.keys(demoAccounts).filter(id=>demoAccounts[id].role===prefs.role);
 if(!ids.includes(demoPendingId))demoPendingId=ids.length===1?ids[0]:null;
 const r=roles.find(x=>x.id===prefs.role);
 return '<div class="role-choice-list" id="onboardIdentities">'+ids.map(id=>'<button class="role-choice '+(id===demoPendingId?'selected':'')+'" data-demo-id="'+id+'" aria-pressed="'+(id===demoPendingId)+'"><span class="choice-symbol">'+icon(r.i)+'</span><span class="choice-label">'+escapeHTML(demoAccounts[id].name)+'</span><span class="role-check">'+(id===demoPendingId?icon('check'):'')+'</span></button>').join('')+'</div>';
}
function demoFinish(){
 if(!demoPendingId||demoAccounts[demoPendingId]?.role!==prefs.role)return;
 const u=new URL('/',location.origin);
 u.searchParams.set('demo',demoPendingId);
 u.searchParams.set('finish','1');
 u.searchParams.set('features',prefs.features.filter(id=>demoFeatureOptions().some(x=>x.id===id)).join(','));
 u.searchParams.set('locale',prefs.locale);
 location.assign(u.toString());
}
"""+s[end:]
one("document.addEventListener('click',e=>{const b=e.target.closest('[data-demo-id],[data-demo-switch]');if(!b)return;e.preventDefault();e.stopImmediatePropagation();demoChoose(b.dataset.demoId||b.dataset.demoSwitch,b.dataset.demoId?'choose':'open')},true);",
"""document.addEventListener('click',e=>{const b=e.target.closest('[data-demo-id],[data-demo-switch],[data-demo-finish]');if(!b)return;e.preventDefault();e.stopImmediatePropagation();if(b.dataset.demoId){if(demoAccounts[b.dataset.demoId]?.role===prefs.role){demoPendingId=b.dataset.demoId;setStep('identity')}}else if(b.dataset.demoFinish){demoFinish()}else demoChoose(b.dataset.demoSwitch,'open')},true);""")
old=next(l for l in s.splitlines() if "b.insertAdjacentHTML('beforeend',demoIdentityChoices())" in l)
one(old,r'''    # Role -> features -> demo identity -> original V5.5 warmup.
    one("f.innerHTML=btnAction(tr('next'),'setup');}", "f.innerHTML=btnAction('Quay lại','welcome',false)+btnAction(tr('next'),'features');}")
    one("const index={welcome:0,role:1,setup:2,features:3,warmup:4}[s]", "const index={welcome:0,role:1,setup:2,features:2,identity:3,warmup:4}[s]")
    one(chr(36)+"{features.map(x=>", chr(36)+"{demoFeatureOptions().map(x=>")
    one(chr(36)+"{tr('featureQ')}</h1><p>"+chr(36)+"{tr('featureSub')}", chr(36)+"{prefs.role==='lawyer'?'Bạn muốn luật sư có những tính năng gì?':prefs.role==='customer'?'Bạn muốn khách hàng có những tính năng gì?':tr('featureQ')}</h1><p>"+chr(36)+"{tr('featureSub')}")
    one("f.innerHTML=btnAction(tr('skip'),'warmup',false)+btnAction(tr('next'),'warmup');}", "f.innerHTML=btnAction('Quay lại','role',false)+btnAction(tr('next'),'identity');}")
    one("if(s==='warmup'){b.innerHTML=", """if(s==='identity'){b.innerHTML='<div class="onboard-mark">'+icon('user')+'</div><h1>'+(prefs.role==='lawyer'?'Bạn muốn là luật sư nào?':prefs.role==='customer'?'Bạn muốn là khách hàng nào?':'Chọn tài khoản demo')+'</h1><p>Mỗi tài khoản có không gian làm việc riêng trong bản thử nghiệm.</p>'+demoIdentityChoices();f.innerHTML=btnAction('Quay lại','features',false)+'<button class="primary" data-demo-finish="1" '+(demoPendingId?'':'disabled')+'>'+tr('next')+'</button>';}
 if(s==='warmup'){b.innerHTML=""")''')
one("if(target.dataset.role){demoChoose(target.dataset.role===demoAccount.role?demoId:demoDefault[target.dataset.role],'choose');return}","if(target.dataset.role){demoSelectRole(target.dataset.role);return}")
one("if(demoParams.get('choose')==='1')setStep('role');\nelse if(demoParams.get('open')==='1'||storage.getItem('lawvn-onboarded')==='1')openApp();",
"""if(demoParams.get('finish')==='1'){
 prefs.role=demoAccount.role;
 prefs.locale='vi';
 prefs.features=[...new Set((demoParams.get('features')||'').split(','))].filter(id=>demoFeatureOptions().some(x=>x.id===id));
 currentPage=prefs.features.find(id=>currentNav().some(x=>x.id===id))||roleDefault[prefs.role];
 storage.setItem('lawvn-preferences',JSON.stringify({role:prefs.role,locale:prefs.locale,features:prefs.features}));
 setStep('warmup');
}else if(demoParams.get('choose')==='1')setStep('role');
else if(demoParams.get('open')==='1'||storage.getItem('lawvn-onboarded')==='1')openApp();""")
s=s.replace("Nh?n s? AI","Nh\u00e2n s\u1ef1 AI").replace("Nh?n s? c?a t?i","Nh\u00e2n s\u1ef1 c\u1ee7a t\u00f4i")
ast.parse(s)
p.write_text(s,encoding="utf-8")
print("ONBOARDING_PATCH_OK")
