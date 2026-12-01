"""
Contract Advisor - web app
--------------------------
Each user types THEIR OWN AI API key on the page (Google Gemini or OpenRouter).
The key travels with each request, is used for that one analysis and is never stored,
written to disk or logged by this server. See README.md for the full disclaimer.

Run (PowerShell, in the same folder as contract_advisor.py):
    pip install flask openai pypdf pydantic python-dateutil
    python webapp.py                      # asks you to set a site password, then serves http://127.0.0.1:5000
    python webapp.py --share              # public https link for clients anywhere (needs cloudflared)
    python webapp.py --host 0.0.0.0       # reachable only from devices on your own network
The site only exists while this script is running; Ctrl+C shuts it down.
Uploaded contracts are processed in a temporary file that is deleted right after.
"""
import argparse
import atexit
import collections
import hmac
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date
from getpass import getpass
from pathlib import Path

import openai
from flask import Flask, jsonify, redirect, render_template_string, request, session

import contract_advisor as ca

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)  # random each run: old logins die when you restart
app.config.update(
    MAX_CONTENT_LENGTH=ca.MAX_PDF_BYTES,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_HTTPONLY=True,
)

# Hosted mode (env vars, for `gunicorn webapp:app`): WEBAPP_PASSWORD gates the page;
# WEBAPP_OPEN=1 removes the gate for a public demo (visitors use their own key).
PASSWORD = os.getenv("WEBAPP_PASSWORD", "")
# WEBAPP_USERS="alice:pass1,bob:pass2" gives each person their own account (split at the first ":"; no commas in passwords)
USERS = dict(p.strip().split(":", 1) for p in os.getenv("WEBAPP_USERS", "").split(",") if ":" in p)
OPEN = os.getenv("WEBAPP_OPEN") == "1"
HOSTED = bool(os.getenv("RENDER") or os.getenv("SPACE_ID"))
if HOSTED:
    app.config["SESSION_COOKIE_SECURE"] = True
SHARE = False
_fails: dict = {}  # ip -> (failed_count, locked_until)

PAGE = """<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contract Advisor</title>
<style>
 :root{--mg:#A50064;--pk:#F25CA8;--pl:#FFE0EF;--bg:#FFF5FA;--ink:#2B0A1E;--plum:#4B0A33;--line:#F3D3E5;--mute:#8A6679}
 *{box-sizing:border-box}
 body{font-family:"Be Vietnam Pro",system-ui,"Segoe UI",sans-serif;background:var(--bg);color:var(--ink);margin:0;line-height:1.5}
 main{max-width:960px;margin:0 auto;padding:20px 16px 64px}
 header{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px}
 .brand{display:flex;align-items:center;gap:12px}
 .logo{width:44px;height:44px;border-radius:14px;background:var(--mg);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:1.2rem}
 h1{font-size:1.35rem;margin:0;color:var(--plum)} .sub{color:var(--mute);font-size:.9rem;margin:0}
 .card{background:#fff;border:1px solid var(--line);border-radius:20px;padding:20px;margin-bottom:16px}
 .step{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--plum);margin-bottom:12px}
 .step b{width:30px;height:30px;border-radius:15px;background:var(--pk);color:var(--plum);display:flex;align-items:center;justify-content:center}
 label{display:block;font-weight:600;margin:12px 0 4px;font-size:.92rem}
 input[type=password],input[type=text],input[type=number],select{width:100%;padding:11px 12px;border:1.5px solid var(--line);border-radius:12px;font-size:1rem;font-family:inherit;background:#fff}
 input:focus,select:focus{outline:2px solid var(--pk);border-color:var(--pk)}
 button{padding:11px 20px;border:0;border-radius:24px;background:var(--mg);color:#fff;font-size:1rem;font-weight:600;cursor:pointer;font-family:inherit}
 button.ghost{background:#fff;color:var(--mg);border:1.5px solid var(--mg)}
 button.small{padding:6px 14px;font-size:.85rem}
 button:disabled{opacity:.55;cursor:wait}
 .row{display:flex;gap:12px;flex-wrap:wrap;align-items:center}.row>*{flex:1 1 200px}
 .seg{display:flex;gap:8px;flex-wrap:wrap}
 .seg label{margin:0;flex:1 1 200px;border:1.5px solid var(--line);border-radius:14px;padding:10px 14px;cursor:pointer;font-weight:600}
 .seg input{margin-right:8px;accent-color:var(--mg)}
 .seg label:has(input:checked){border-color:var(--mg);background:var(--pl)}
 .warn{background:var(--pl);border-left:6px solid var(--pk);border-radius:12px;padding:12px 14px;font-size:.9rem;margin-top:12px}
 .warn.strong{background:var(--plum);color:#fff;border-left-color:var(--pk)} .warn a{color:inherit}
 .pill{display:inline-block;border-radius:20px;padding:3px 12px;font-size:.82rem;font-weight:600;background:var(--line);color:var(--mute)}
 .pill.ok{background:#d8f5e3;color:#14602f}.pill.bad{background:#fde0e0;color:#a11}
 .err{color:#a11;margin-top:12px;font-weight:600}
 .note{font-size:.85rem;color:var(--mute);margin-top:10px}
 #drop{border:2px dashed var(--pk);border-radius:18px;background:var(--bg);padding:28px;text-align:center;cursor:pointer}
 #drop.over{background:var(--pl)} #drop strong{color:var(--mg)}
 .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;margin:16px 0}
 .tile{border-radius:18px;padding:16px;background:#fff;border:1px solid var(--line)}
 .tile.dark{background:var(--plum);color:#fff;border-color:var(--plum)}
 .tile .k{font-size:.78rem;font-weight:700;letter-spacing:.5px;color:var(--mg)} .tile.dark .k{color:var(--pk)}
 .tile .v{font-size:2rem;font-weight:700;line-height:1.15;margin:4px 0}
 .tile .d{font-size:.88rem;color:var(--mute)} .tile.dark .d{color:#FFD9EC}
 .banner{background:var(--mg);color:#fff;border-radius:18px;padding:16px 18px;font-size:1.02rem}
 .banner.sum{background:#fff;color:var(--plum);border:2px solid var(--pk);font-weight:600}
 h2{font-size:1.1rem;color:var(--plum);margin:22px 0 8px}
 .bars{display:flex;flex-direction:column;gap:8px}
 .bar{display:flex;align-items:center;gap:10px}.bar .lb{width:110px;font-size:.9rem;flex:none}
 .bar .tr{flex:1;background:var(--line);border-radius:8px;height:26px}.bar .fl{height:26px;border-radius:8px;background:var(--mg)}
 .bar .fl.last{background:var(--pk)} .bar .v{width:200px;flex:none;font-weight:700;font-size:.92rem}
 details{border:1px solid var(--line);border-radius:14px;padding:10px 14px;margin-bottom:8px;background:#fff}
 summary{cursor:pointer;font-weight:600;color:var(--plum)}
 .quote{border-left:5px solid var(--pk);padding:4px 12px;margin:8px 0;font-style:italic;background:var(--bg);border-radius:0 10px 10px 0}
 .quote small{display:block;font-style:normal;color:var(--mute)}
 .item{border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin-bottom:8px;background:#fff}
 .item h3{margin:0 0 4px;font-size:1rem;color:var(--plum)}
 .eg{background:var(--bg);border-radius:10px;padding:8px 10px;margin-top:8px;font-size:.92rem}
 ul.plain{margin:0;padding-left:20px}
 .disc{background:var(--plum);color:#fff;border-radius:16px;padding:14px 16px;margin-top:20px;font-size:.9rem}
 .tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
 .tabs button{background:#fff;color:var(--mg);border:1.5px solid var(--mg)} .tabs button.on{background:var(--mg);color:#fff}
 .hide{display:none}
 @media print{header,#setup,.noprint{display:none!important}body{background:#fff}.card{border:0}}
</style></head><body><main>
{% if not ok %}
 <div class="card" style="max-width:400px;margin:60px auto">
  <div class="brand"><div class="logo">CA</div><div><h1>Contract Advisor</h1><p class="sub">Đăng nhập để tiếp tục.</p></div></div>
  <form method="post" action="/login">
   {% if users %}<label for="u">Tài khoản</label><input id="u" name="username" autocomplete="username" autofocus required>{% endif %}
   <label for="p">Mật khẩu</label><input id="p" type="password" name="password" autocomplete="current-password" required>
   <p><button type="submit">Đăng nhập</button></p>
  </form>
  {% if error %}<div class="err">{{ error }}</div>{% endif %}
 </div>
{% else %}
 <header>
  <div class="brand"><div class="logo">CA</div><div><h1>Contract Advisor</h1><p class="sub">Trợ lí đọc hợp đồng · We love Momo</p></div></div>
  <form method="post" action="/logout"><button class="ghost small" type="submit">Đăng xuất</button></form>
 </header>
 <div class="banner">Báo cáo chỉ cung cấp thông tin, không phải tư vấn pháp lý hay tài chính, và không thay thế chuyên gia có chuyên môn. Quyết định luôn là của bạn.</div>

 <div id="setup">
 <div class="card" style="margin-top:16px">
  <div class="step"><b>1</b>Kết nối AI (key của bạn, hoặc chạy offline)</div>
  <div class="seg" id="prov">
   <label><input type="radio" name="provider" value="gemini" checked>Google Gemini</label>
   <label><input type="radio" name="provider" value="openrouter">OpenRouter</label>
   {% if not hosted %}<label><input type="radio" name="provider" value="ollama">Ollama (offline, trên máy)</label>{% endif %}
  </div>
  <div id="hint-gemini" class="warn">
   <b>Lấy key Gemini:</b> mở <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">aistudio.google.com/apikey</a>, đăng nhập Google và tạo key.<br>
   <b>Lưu ý riêng tư:</b> theo <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noopener noreferrer">điều khoản của Google</a>, với bản miễn phí, Google có thể dùng nội dung bạn gửi để cải thiện sản phẩm và người duyệt có thể đọc. Chỉ dùng key miễn phí cho hợp đồng mẫu hoặc không nhạy cảm. Với hợp đồng thật, dùng key của dự án có bật thanh toán.
  </div>
  <div id="hint-openrouter" class="warn hide">
   <b>Lấy key OpenRouter:</b> mở <a href="https://openrouter.ai/keys" target="_blank" rel="noopener noreferrer">openrouter.ai/keys</a> và tạo key.<br>
   <b>Lưu ý riêng tư:</b> nội dung được chuyển tới nhà cung cấp mô hình mà OpenRouter chọn; chính sách dữ liệu tùy từng nhà cung cấp. Hãy tự đọc chính sách trước khi gửi hợp đồng thật.
  </div>
  <div id="hint-ollama" class="warn hide">
   <b>Chế độ offline:</b> không cần key, hợp đồng không rời khỏi máy bạn. Cần cài <a href="https://ollama.com/download" target="_blank" rel="noopener noreferrer">Ollama</a>, chạy <code>ollama pull qwen2.5:7b</code>, và đặt <code>OLLAMA_CONTEXT_LENGTH=16384</code> trước khi mở Ollama (mặc định quá ngắn cho hợp đồng). Chỉ chạy được khi trang web chạy trên chính máy có Ollama. Chất lượng trích xuất thấp hơn Gemini; hãy đối chiếu kỹ với câu gốc.
  </div>
  <div class="row">
   <div id="keybox"><label for="key">API key</label><input id="key" type="password" autocomplete="off" spellcheck="false" placeholder="Dán key vào đây"></div>
   <div><label for="model">Mô hình (để trống nếu không rõ)</label><input id="model" type="text" autocomplete="off" placeholder="gemini-2.5-flash"></div>
  </div>
  <div class="row" style="margin-top:12px">
   <label style="font-weight:400;margin:0"><input type="checkbox" id="remember"> Nhớ key trong tab này (xóa khi đóng tab)</label>
   <div><button class="ghost small" id="chk" type="button">Kiểm tra key</button> <span id="chkres" class="pill">chưa kiểm tra</span></div>
  </div>
  <div class="note">Key chỉ đi cùng yêu cầu phân tích của bạn qua kết nối của trang này. Máy chủ không lưu, không ghi log và không ghi ra đĩa. Nội dung hợp đồng được gửi tới nhà cung cấp AI bạn chọn.</div>
 </div>
 <div class="card">
  <div class="step"><b>2</b>Tải hợp đồng lên</div>
  <form id="f">
   <div id="drop"><strong id="fname">Kéo thả tệp vào đây hoặc bấm để chọn</strong><div class="note">.pdf có chữ chọn được, hoặc .txt (tối đa 20 MB). PDF scan dạng ảnh chưa đọc được.</div></div>
   <input id="file" type="file" name="file" accept=".pdf,.txt" class="hide" required>
   <label for="inf">Lạm phát giả định mỗi năm, % (không bắt buộc)</label>
   <input id="inf" type="number" name="inflation" step="0.1" min="-50" max="500" placeholder="ví dụ 4">
   <p><button id="go" type="submit">Phân tích hợp đồng</button></p>
  </form>
  <div id="err" class="err"></div>
 </div>
 </div>

 <div id="out" class="hide">
  <div class="row noprint" style="margin:8px 0"><button class="ghost small" id="again" type="button" style="flex:0 0 auto">← Phân tích tệp khác</button><button class="ghost small" id="print" type="button" style="flex:0 0 auto">In / lưu PDF</button></div>
  <div id="tabs" class="tabs"></div><div id="rep"></div>
 </div>

 <script>
 const $=id=>document.getElementById(id);
 const PRESET={gemini:'gemini-2.5-flash',openrouter:'google/gemini-2.5-flash',ollama:'qwen2.5:7b'};
 function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
 function prov(){return document.querySelector('input[name=provider]:checked').value}
 function syncProv(){const p=prov();$('hint-gemini').classList.toggle('hide',p!=='gemini');$('hint-openrouter').classList.toggle('hide',p!=='openrouter');$('hint-ollama').classList.toggle('hide',p!=='ollama');$('keybox').classList.toggle('hide',p==='ollama');$('model').placeholder=PRESET[p];$('chkres').className='pill';$('chkres').textContent='chưa kiểm tra'}
 document.querySelectorAll('input[name=provider]').forEach(r=>r.addEventListener('change',syncProv));
 try{const k=sessionStorage.getItem('ca_key');if(k){$('key').value=k;$('remember').checked=true}}catch(_){}
 $('remember').addEventListener('change',()=>{try{if(!$('remember').checked)sessionStorage.removeItem('ca_key')}catch(_){}});
 syncProv();
 function remember(){try{if($('remember').checked)sessionStorage.setItem('ca_key',$('key').value)}catch(_){}}

 const drop=$('drop'),file=$('file');
 drop.addEventListener('click',()=>file.click());
 file.addEventListener('change',()=>{$('fname').textContent=file.files[0]?file.files[0].name:'Kéo thả tệp vào đây hoặc bấm để chọn'});
 ['dragover','dragenter'].forEach(t=>drop.addEventListener(t,e=>{e.preventDefault();drop.classList.add('over')}));
 ['dragleave','drop'].forEach(t=>drop.addEventListener(t,e=>{e.preventDefault();drop.classList.remove('over')}));
 drop.addEventListener('drop',e=>{if(e.dataTransfer.files.length){file.files=e.dataTransfer.files;file.dispatchEvent(new Event('change'))}});

 function creds(){return {provider:prov(),api_key:$('key').value.trim(),model:$('model').value.trim()}}
 $('chk').addEventListener('click',async()=>{
  const r=$('chkres');r.className='pill';r.textContent='đang kiểm tra...';$('chk').disabled=true;
  try{const res=await fetch('/api/check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(creds())});
   if(res.status===401){location.reload();return}
   const j=await res.json();
   if(res.ok){r.className='pill ok';r.textContent='key dùng được';remember()}else{r.className='pill bad';r.textContent=j.error||'lỗi'}
  }catch(_){r.className='pill bad';r.textContent='không kết nối được'}
  $('chk').disabled=false});

 const pct=x=>x==null?'—':(x*100).toFixed(2).replace('.',',')+'%';
 const num=x=>x==null?'—':Number(x).toLocaleString('vi-VN',{maximumFractionDigits:2});
 function tile(cls,k,v,d){const t=el('div','tile '+cls);t.append(el('div','k',k),el('div','v',v),el('div','d',d));return t}
 function list(items){const u=el('ul','plain');items.forEach(i=>u.append(el('li',null,i)));return u}

 function renderOne(c){
  const ext=c.extraction,m=c.metrics,a=c.advice,box=el('div');
  box.append(el('div','banner sum',a.plain_summary));
  const tiles=el('div','tiles');
  const pg=m.payment_growth,rt=m.returns||{},ar=m.auto_renewal||{};
  if(pg)tiles.append(tile('dark','CHI PHÍ THẬT',pct(pg.cagr_nominal)+'/năm','Phí tăng mỗi năm (CAGR). Tổng cam kết: '+num(pg.total_commitment)+' '+(ext.payments.currency||'')+(pg.real_cagr!=null?'. Sau lạm phát: '+pct(pg.real_cagr):'')));
  else if(rt.computable)tiles.append(tile('dark','LỢI SUẤT THỰC NHẬN',pct(rt.net_annual_return_irr)+'/năm','IRR sau phí và thuế. Trước phí và thuế: '+pct(rt.gross_annual_return_irr)+(rt.real_net_return_after_inflation!=null?'. Sau lạm phát: '+pct(rt.real_net_return_after_inflation):'')));
  else tiles.append(tile('dark','CHI PHÍ THẬT','Chưa tính được',rt.reason||'Hợp đồng thiếu số liệu để tính.'));
  if(ar.notice_deadline){const n=ar.days_until_deadline;tiles.append(tile('','HẠN CHÓT BÁO KHÔNG GIA HẠN',ar.notice_deadline,n>=0?'Còn '+n+' ngày. Cần kiểm tra cách tính ngày trong hợp đồng.':'Đã qua '+(-n)+' ngày. Cần kiểm tra cách tính ngày trong hợp đồng.'))}
  else tiles.append(tile('','HẠN CHÓT BÁO KHÔNG GIA HẠN','Chưa xác định','Hợp đồng thiếu ngày đáo hạn hoặc số ngày báo trước.'));
  const lab={yes:'Có',no:'Không',unclear:'Chưa rõ'};
  tiles.append(tile('','TỰ GIA HẠN',lab[ext.auto_renewal.present]||'Chưa rõ',(ext.auto_renewal.renewal_term_months?'Kỳ gia hạn '+ext.auto_renewal.renewal_term_months+' tháng. ':'')+'Đổi điều khoản đơn phương: '+(lab[ext.auto_renewal.issuer_can_change_unilaterally]||'Chưa rõ')));
  box.append(tiles);

  const sch=ext.payments.schedule||[];
  if(sch.length>=2){
   box.append(el('h2',null,'Khoản phải trả theo từng kỳ'));
   const bars=el('div','bars'),mx=Math.max(...sch.map(s=>s.amount))||1;
   sch.forEach((s,i)=>{const b=el('div','bar'),tr=el('div','tr'),fl=el('div','fl'+(i===sch.length-1?' last':''));
    fl.style.width=Math.max(2,s.amount/mx*100)+'%';tr.append(fl);
    const g=i>0&&sch[i-1].amount>0?' ('+(s.amount/sch[i-1].amount-1>=0?'+':'')+((s.amount/sch[i-1].amount-1)*100).toFixed(1).replace('.',',')+'%)':'';
    b.append(el('div','lb',s.period_label),tr,el('div','v',num(s.amount)+g));bars.append(b)});
   box.append(bars);
   if(pg&&!pg.uniform)box.append(el('div','warn','Mức tăng mỗi kỳ không đều, nên CAGR chỉ là mức trung bình; hãy xem từng kỳ ở trên.'))
  }
  if(rt.computable&&rt.cagr_note)box.append(el('div','note',rt.cagr_note));

  box.append(el('h2',null,'Giải thích bằng lời thường'));
  [['Về lợi suất / chi phí',a.returns_explanation],['Về tự gia hạn',a.auto_renewal_explanation],['Về thanh toán tự động',a.payment_explanation]].forEach(([t,x])=>{
   const d=el('details');d.append(el('summary',null,t),el('p',null,x));d.open=true;box.append(d)});

  const ev=[].concat(ext.financial.evidence||[],ext.auto_renewal.evidence||[],ext.payments.evidence||[]);
  if(ev.length){box.append(el('h2',null,'Câu gốc trong hợp đồng (bằng chứng)'));
   ev.forEach(e=>{const q=el('div','quote','“'+e.quote+'”');if(e.clause_ref)q.append(el('small',null,e.clause_ref));box.append(q)})}

  if(a.legal_observations.length){box.append(el('h2',null,'Điểm pháp lý đáng lưu ý'));
   a.legal_observations.forEach(o=>{const i=el('div','item');i.append(el('h3',null,o.topic),el('div',null,o.what_the_contract_says),el('div','note',o.why_it_matters_plain_language));
    if(o.verify_with_professional)i.append(el('span','pill ok','Nên hỏi chuyên gia'));box.append(i)})}
  if(a.negotiation_points.length){box.append(el('h2',null,'Điểm có thể đề nghị bên kia (không đảm bảo được chấp nhận)'));
   a.negotiation_points.forEach(n=>{const i=el('div','item');i.append(el('h3',null,n.point_to_raise),el('div',null,n.reason),el('div','eg','Ví dụ câu hỏi: '+n.example_wording));box.append(i)})}
  if(a.questions_for_issuer.length){box.append(el('h2',null,'Câu nên hỏi bên phát hành'));box.append(list(a.questions_for_issuer))}
  if(a.information_gaps.length){box.append(el('h2',null,'Thông tin còn thiếu hoặc chưa rõ'));box.append(list(a.information_gaps))}
  return box}

 function render(j){
  const rep=$('rep'),tabs=$('tabs');rep.replaceChildren();tabs.replaceChildren();
  const views=j.contracts.map(renderOne);
  j.contracts.forEach((c,i)=>{const v=views[i];rep.append(v);
   const b=el('button',i===0?'on':'',c.extraction.contract_title||('Hợp đồng '+(i+1)));b.type='button';
   b.addEventListener('click',()=>{views.forEach((x,k)=>x.classList.toggle('hide',k!==i));[...tabs.children].forEach((x,k)=>x.classList.toggle('on',k===i))});
   if(j.contracts.length>1)tabs.append(b);if(i>0)v.classList.add('hide')});
  rep.append(el('div','disc',j.disclaimer),el('div','note','Phân tích bằng '+j.provider+' · '+j.model+'. Kết quả có thể khác khi dùng nhà cung cấp hoặc mô hình khác.'));
  $('setup').classList.add('hide');$('out').classList.remove('hide');window.scrollTo(0,0)}
 $('again').addEventListener('click',()=>{$('out').classList.add('hide');$('setup').classList.remove('hide')});
 $('print').addEventListener('click',()=>window.print());

 $('f').addEventListener('submit',async e=>{
  e.preventDefault();$('err').textContent='';const go=$('go');go.disabled=true;go.textContent='Đang phân tích... (có thể mất một phút)';
  try{const fd=new FormData($('f'));const c=creds();fd.append('provider',c.provider);fd.append('api_key',c.api_key);fd.append('model',c.model);
   const r=await fetch('/analyze',{method:'POST',body:fd});
   if(r.status===401){location.reload();return}
   const j=await r.json();
   if(!r.ok)$('err').textContent=j.error||'Có lỗi xảy ra.';else{remember();render(j)}
  }catch(_){$('err').textContent='Không kết nối được tới máy chủ.'}
  go.disabled=false;go.textContent='Phân tích hợp đồng'});
 </script>
{% endif %}
</main></body></html>"""


@app.after_request
def harden(resp):
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )
    return resp


def client_ip() -> str:
    # behind the tunnel every request comes from 127.0.0.1; the real client IP is in this header
    return (request.headers.get("CF-Connecting-IP") if SHARE else None) or request.remote_addr


def page(error: str = ""):
    return render_template_string(PAGE, ok=OPEN or session.get("ok", False), error=error, hosted=HOSTED, users=bool(USERS))


@app.get("/")
def index():
    return page()


@app.post("/login")
def login():
    user = request.form.get("username", "")[:50] if USERS else ""
    # keyed by account when accounts exist: behind a proxy the client IP cannot be trusted
    key = ("u", user) if USERS else client_ip()
    n, until = _fails.get(key, (0, 0))
    if time.time() < until:
        return page("Thử sai quá nhiều lần. Chờ một phút rồi thử lại."), 429
    want = USERS.get(user, "") if USERS else PASSWORD
    got = request.form.get("password", "")
    if want and hmac.compare_digest(got.encode(), want.encode()):
        session["ok"] = True
        _fails.pop(key, None)
        return redirect("/")
    if len(_fails) < 10000:
        n += 1
        _fails[key] = (n, time.time() + 60 if n >= 5 else 0)
    return page("Sai tài khoản hoặc mật khẩu." if USERS else "Sai mật khẩu."), 401


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/")


def friendly(e: Exception, cfg) -> tuple:
    """(message in Vietnamese, http status); the key is never echoed back."""
    if isinstance(e, openai.AuthenticationError) or isinstance(e, openai.PermissionDeniedError):
        return "Key không hợp lệ hoặc không có quyền dùng mô hình này.", 400
    if isinstance(e, openai.RateLimitError):
        return "Key đã hết hạn mức hoặc bị giới hạn tốc độ. Chờ một lúc hoặc kiểm tra gói của bạn.", 429
    if isinstance(e, openai.NotFoundError):
        return "Không tìm thấy mô hình này ở nhà cung cấp. Kiểm tra lại tên mô hình.", 400
    if isinstance(e, (openai.APIConnectionError, openai.APITimeoutError)):
        return "Không kết nối được tới nhà cung cấp AI.", 502
    return "Phân tích thất bại: " + ca.scrub(str(e), cfg)[:300], 500


def read_cfg(src):
    if HOSTED and src.get("provider") == "ollama":
        raise ValueError("Unknown provider")  # Ollama only makes sense on the user's own machine
    return ca.make_config(src.get("provider", ""), src.get("api_key", ""), src.get("model", ""))


@app.post("/api/check")
def check():
    if not (OPEN or session.get("ok")):
        return jsonify(error="Vui lòng đăng nhập."), 401
    try:
        cfg = read_cfg(request.get_json(silent=True) or {})
    except ValueError as e:
        return jsonify(error=str(e)), 400
    try:
        ca.get_client(cfg).chat.completions.create(
            model=cfg.model, max_tokens=5, messages=[{"role": "user", "content": "ping"}])
    except Exception as e:
        msg, code = friendly(e, cfg)
        return jsonify(error=msg), code
    return jsonify(ok=True)


@app.post("/analyze")
def analyze():
    if not (OPEN or session.get("ok")):
        return jsonify(error="Vui lòng đăng nhập."), 401
    try:
        cfg = read_cfg(request.form)
    except ValueError as e:
        return jsonify(error=f"Thiếu hoặc sai thông tin kết nối AI: {e}"), 400
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="Hãy chọn một tệp trước."), 400
    suffix = Path(f.filename).suffix.lower()
    if suffix not in (".pdf", ".txt"):
        return jsonify(error="Chỉ hỗ trợ tệp .pdf hoặc .txt."), 400
    try:
        raw = request.form.get("inflation", "").strip()
        inflation = float(raw.replace(",", ".")) / 100 if raw else None
    except ValueError:
        return jsonify(error="Lạm phát phải là một số."), 400

    try:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ("contract" + suffix)  # fixed name: the uploaded filename is never used
            f.save(path)
            try:
                text = ca.load_content(path)
            except ValueError as e:
                return jsonify(error=str(e)), 400
        out = []
        for ext in ca.extract(text, cfg):
            metrics = ca.compute_metrics(ext, inflation, date.today())
            out.append({"extraction": ext.model_dump(), "metrics": metrics, "advice": ca.advise(ext, metrics, cfg)})
    except Exception as e:
        print("Analysis failed:", type(e).__name__, ca.scrub(str(e), cfg)[:300], file=sys.stderr)
        msg, code = friendly(e, cfg)
        return jsonify(error=msg), code
    return jsonify(contracts=out, disclaimer=ca.DISCLAIMER, provider=cfg.label, model=cfg.model)


TUNNEL_WAIT = 60  # seconds to wait for the tunnel to connect


def start_tunnel(port: int) -> str:
    exe = shutil.which("cloudflared")
    if not exe:
        sys.exit("cloudflared not found. Install it with:  winget install --id Cloudflare.cloudflared\nthen close and reopen PowerShell.")
    # http2 (TCP 443) instead of the default QUIC (UDP 7844), which many networks silently block
    proc = subprocess.Popen([exe, "tunnel", "--protocol", "http2", "--url", f"http://127.0.0.1:{port}"],
                            stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    atexit.register(proc.terminate)  # tunnel dies with this script
    urls, tail, ready = [], collections.deque(maxlen=15), threading.Event()

    def pump():  # keeps reading so the pipe never fills
        for line in proc.stderr:
            tail.append(line.rstrip())
            m = re.search(r"https://[-a-z0-9]+\.trycloudflare\.com", line)
            if m:
                urls.append(m.group(0))
            if "Registered tunnel connection" in line:
                ready.set()

    threading.Thread(target=pump, daemon=True).start()
    if not ready.wait(TUNNEL_WAIT):
        print("\nWARNING: the tunnel has not confirmed a connection. Clients may not be able to open the link.")
        print("Last cloudflared output:\n  " + "\n  ".join(tail) + "\n")
    if not urls:
        sys.exit("Could not start the tunnel.")
    return urls[0]


def ask_password() -> str:
    while True:
        pw = getpass("Set a password for this web app (min 8 characters): ")
        if len(pw) < 8:
            print("Too short.")
        elif pw != getpass("Repeat password: "):
            print("Passwords do not match.")
        else:
            return pw


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--share", action="store_true", help="public https link via Cloudflare Tunnel")
    args = ap.parse_args()
    PASSWORD = os.getenv("WEBAPP_PASSWORD") or ask_password()
    if args.share:
        SHARE, args.host = True, "127.0.0.1"  # only the tunnel may reach the server
        app.config["SESSION_COOKIE_SECURE"] = True  # the tunnel link is https
        print(f"\nGive clients this link: {start_tunnel(args.port)}  (it changes every run; Ctrl+C closes it)\n")
    else:
        print(f"\nOpen http://{'127.0.0.1' if args.host == '127.0.0.1' else '<this-PC-IP>'}:{args.port}  (Ctrl+C to stop)\n")
    app.run(host=args.host, port=args.port, threaded=True)
