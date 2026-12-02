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
<style>.lang{display:flex;gap:4px}.lang button{padding:4px 10px;font-size:.85rem;background:#fff;color:var(--mg);border:1.5px solid var(--mg);border-radius:10px;cursor:pointer}.lang button.on{background:var(--mg);color:#fff}</style>
{% if not ok %}
 <div class="card" style="max-width:400px;margin:60px auto">
  <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:8px"><div class="brand"><div class="logo">CA</div><div><h1>Contract Advisor</h1><p class="sub" data-i="sub_login"></p></div></div><div class="lang"><button type="button" data-lang="vi">VI</button><button type="button" data-lang="en">EN</button></div></div>
  <form method="post" action="/login">
   {% if users %}<label for="u" data-i="lbl_user"></label><input id="u" name="username" autocomplete="username" autofocus required>{% endif %}
   <label for="p" data-i="lbl_pass"></label><input id="p" type="password" name="password" autocomplete="current-password" required>
   <p><button type="submit" data-i="btn_login"></button></p>
  </form>
  {% if error %}<div class="err" data-i="{{ error }}"></div>{% endif %}
 </div>
{% else %}
 <header>
  <div class="brand"><div class="logo">CA</div><div><h1>Contract Advisor</h1><p class="sub" data-i="tag"></p></div></div>
  <div class="row" style="align-items:center;gap:8px;flex:0 0 auto"><div class="lang"><button type="button" data-lang="vi">VI</button><button type="button" data-lang="en">EN</button></div>
  <form method="post" action="/logout"><button class="ghost small" type="submit" data-i="btn_logout"></button></form></div>
 </header>
 <div class="banner" data-i="banner"></div>

 <div id="setup">
 <div class="card" style="margin-top:16px">
  <div class="step"><b>1</b><span data-i="s1"></span></div>
  <div class="seg" id="prov">
   <label><input type="radio" name="provider" value="gemini" checked>Google Gemini</label>
   <label><input type="radio" name="provider" value="openrouter">OpenRouter</label>
   {% if not hosted %}<label><input type="radio" name="provider" value="ollama"><span data-i="prov_ollama"></span></label>{% endif %}
  </div>
  <div id="hint-gemini" class="warn" data-h="hint_gemini"></div>
  <div id="hint-openrouter" class="warn hide" data-h="hint_or"></div>
  <div id="hint-ollama" class="warn hide" data-h="hint_ol"></div>
  <div class="row">
   <div id="keybox"><label for="key">API key</label><input id="key" type="password" autocomplete="off" spellcheck="false" data-ph="ph_key"></div>
   <div><label for="model" data-i="lbl_model"></label><input id="model" type="text" autocomplete="off"></div>
  </div>
  <div class="row" style="margin-top:12px">
   <label style="font-weight:400;margin:0"><input type="checkbox" id="remember"> <span data-i="remember"></span></label>
   <div><button class="ghost small" id="chk" type="button" data-i="chk_btn"></button> <span id="chkres" class="pill"></span></div>
  </div>
  <div class="note" data-i="key_note"></div>
 </div>
 <div class="card">
  <div class="step"><b>2</b><span data-i="s2"></span></div>
  <form id="f">
   <div id="drop"><strong id="fname"></strong><div class="note" data-i="drop_n"></div></div>
   <input id="file" type="file" name="file" accept=".pdf,.txt" class="hide" required>
   <label for="inf" data-i="lbl_inf"></label>
   <input id="inf" type="number" name="inflation" step="0.1" min="-50" max="500" data-ph="ph_inf">
   <p class="note" data-i="lang_note"></p>
   <p><button id="go" type="submit"></button></p>
  </form>
  <div id="err" class="err"></div>
 </div>
 </div>

 <div id="out" class="hide">
  <div class="row noprint" style="margin:8px 0"><button class="ghost small" id="again" type="button" style="flex:0 0 auto" data-i="again"></button><button class="ghost small" id="print" type="button" style="flex:0 0 auto" data-i="print"></button></div>
  <div id="tabs" class="tabs"></div><div id="rep"></div>
 </div>
{% endif %}
 <script>
 const $=id=>document.getElementById(id);
 function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
 // All UI text lives here. Both languages are required for every key. Hint strings contain our own static links only.
 const T={
 vi:{
  sub_login:'Đăng nhập để tiếp tục.',lbl_user:'Tài khoản',lbl_pass:'Mật khẩu',btn_login:'Đăng nhập',
  err_pw:'Sai mật khẩu.',err_acct:'Sai tài khoản hoặc mật khẩu.',err_lock:'Thử sai quá nhiều lần. Chờ một phút rồi thử lại.',
  tag:'Trợ lí đọc hợp đồng · We love Momo',btn_logout:'Đăng xuất',
  banner:'Báo cáo chỉ cung cấp thông tin, không phải tư vấn pháp lý hay tài chính, và không thay thế chuyên gia có chuyên môn. Quyết định luôn là của bạn.',
  s1:'Kết nối AI (key của bạn, hoặc chạy offline)',prov_ollama:'Ollama (offline, trên máy)',
  hint_gemini:'<b>Lấy key Gemini:</b> mở <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">aistudio.google.com/apikey</a>, đăng nhập Google và tạo key.<br><b>Lưu ý riêng tư:</b> theo <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noopener noreferrer">điều khoản của Google</a>, với bản miễn phí, Google có thể dùng nội dung bạn gửi để cải thiện sản phẩm và người duyệt có thể đọc. Chỉ dùng key miễn phí cho hợp đồng mẫu hoặc không nhạy cảm. Với hợp đồng thật, dùng key của dự án có bật thanh toán.',
  hint_or:'<b>Lấy key OpenRouter:</b> mở <a href="https://openrouter.ai/keys" target="_blank" rel="noopener noreferrer">openrouter.ai/keys</a> và tạo key.<br><b>Lưu ý riêng tư:</b> nội dung được chuyển tới nhà cung cấp mô hình mà OpenRouter chọn; chính sách dữ liệu tùy từng nhà cung cấp. Hãy tự đọc chính sách trước khi gửi hợp đồng thật.',
  hint_ol:'<b>Chế độ offline:</b> không cần key, hợp đồng không rời khỏi máy bạn. Cần cài <a href="https://ollama.com/download" target="_blank" rel="noopener noreferrer">Ollama</a>, chạy <code>ollama pull qwen2.5:7b</code>, và đặt <code>OLLAMA_CONTEXT_LENGTH=16384</code> trước khi mở Ollama. Chỉ chạy được khi trang web chạy trên chính máy có Ollama. Chất lượng trích xuất thấp hơn Gemini; hãy đối chiếu kỹ với câu gốc.',
  ph_key:'Dán key vào đây',lbl_model:'Mô hình (để trống nếu không rõ)',remember:'Nhớ key trong tab này (xóa khi đóng tab)',
  chk_btn:'Kiểm tra key',chk_none:'chưa kiểm tra',chk_run:'đang kiểm tra...',chk_ok:'key dùng được',chk_conn:'không kết nối được',chk_err:'lỗi',
  key_note:'Key chỉ đi cùng yêu cầu phân tích của bạn qua kết nối của trang này. Máy chủ không lưu, không ghi log và không ghi ra đĩa. Nội dung hợp đồng được gửi tới nhà cung cấp AI bạn chọn.',
  s2:'Tải hợp đồng lên',drop_t:'Kéo thả tệp vào đây hoặc bấm để chọn',drop_n:'.pdf có chữ chọn được, hoặc .txt (tối đa 20 MB). PDF scan dạng ảnh chưa đọc được.',
  lbl_inf:'Lạm phát giả định mỗi năm, % (không bắt buộc)',ph_inf:'ví dụ 4',
  lang_note:'Báo cáo sẽ được viết bằng ngôn ngữ đang chọn ở góc trên (VI/EN), dù hợp đồng viết bằng ngôn ngữ nào. Các câu trích nguyên văn vẫn giữ ngôn ngữ gốc của hợp đồng.',
  go:'Phân tích hợp đồng',go_run:'Đang phân tích... (có thể mất một phút)',
  again:'← Phân tích tệp khác',print:'In / lưu PDF',
  err_generic:'Có lỗi xảy ra.',err_net:'Không kết nối được tới máy chủ.',
  switched:'Đã đổi ngôn ngữ. Hãy phân tích lại để có báo cáo bằng ngôn ngữ mới.',
  r_cost:'CHI PHÍ THẬT',r_yr:'/năm',r_cost_d:(tot,cur,real)=>'Phí tăng mỗi năm (CAGR). Tổng cam kết: '+tot+' '+cur+(real?'. Sau lạm phát: '+real:''),
  r_ret:'LỢI SUẤT THỰC NHẬN',r_ret_d:(g,real)=>'IRR sau phí và thuế. Trước phí và thuế: '+g+(real?'. Sau lạm phát: '+real:''),
  r_nc:'Chưa tính được',r_nc_d:'Hợp đồng thiếu số liệu để tính.',
  r_dl:'HẠN CHÓT BÁO KHÔNG GIA HẠN',r_left:n=>'Còn '+n+' ngày. Cần kiểm tra cách tính ngày trong hợp đồng.',r_past:n=>'Đã qua '+n+' ngày. Cần kiểm tra cách tính ngày trong hợp đồng.',
  r_dl_na:'Chưa xác định',r_dl_na_d:'Hợp đồng thiếu ngày đáo hạn hoặc số ngày báo trước.',
  r_ar:'TỰ GIA HẠN',yes:'Có',no:'Không',unclear:'Chưa rõ',r_term:n=>'Kỳ gia hạn '+n+' tháng. ',r_unil:'Đổi điều khoản đơn phương: ',
  h_sched:'Khoản phải trả theo từng kỳ',w_uneven:'Mức tăng mỗi kỳ không đều, nên CAGR chỉ là mức trung bình; hãy xem từng kỳ ở trên.',
  h_plain:'Giải thích bằng lời thường',e_ret:'Về lợi suất / chi phí',e_ar:'Về tự gia hạn',e_pay:'Về thanh toán tự động',
  h_ev:'Câu gốc trong hợp đồng (bằng chứng)',n_ev:'Các câu trích giữ nguyên ngôn ngữ của hợp đồng.',
  h_legal:'Điểm pháp lý đáng lưu ý',verify:'Nên hỏi chuyên gia',h_neg:'Điểm có thể đề nghị bên kia (không đảm bảo được chấp nhận)',eg:'Ví dụ câu hỏi: ',
  h_q:'Câu nên hỏi bên phát hành',h_gap:'Thông tin còn thiếu hoặc chưa rõ',tab:n=>'Hợp đồng '+n,
  foot:(p,m)=>'Phân tích bằng '+p+' · '+m+'. Kết quả có thể khác khi dùng nhà cung cấp hoặc mô hình khác.'
 },
 en:{
  sub_login:'Sign in to continue.',lbl_user:'Account',lbl_pass:'Password',btn_login:'Sign in',
  err_pw:'Wrong password.',err_acct:'Wrong account or password.',err_lock:'Too many failed attempts. Wait a minute and try again.',
  tag:'Contract reading assistant · We love Momo',btn_logout:'Sign out',
  banner:'This report provides information only. It is not legal or financial advice and does not replace a qualified professional. The decision is always yours.',
  s1:'Connect an AI (your own key, or run offline)',prov_ollama:'Ollama (offline, on this computer)',
  hint_gemini:'<b>Get a Gemini key:</b> open <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">aistudio.google.com/apikey</a>, sign in with Google and create a key.<br><b>Privacy note:</b> under <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noopener noreferrer">Google\\'s terms</a>, on the free tier Google may use what you send to improve its products and human reviewers may read it. Use a free key only for sample or non-sensitive contracts. For real contracts, use a key from a project with billing enabled.',
  hint_or:'<b>Get an OpenRouter key:</b> open <a href="https://openrouter.ai/keys" target="_blank" rel="noopener noreferrer">openrouter.ai/keys</a> and create a key.<br><b>Privacy note:</b> your content is passed to whichever model provider OpenRouter selects; data policies differ by provider. Read the policy yourself before sending a real contract.',
  hint_ol:'<b>Offline mode:</b> no key needed and the contract never leaves your computer. Install <a href="https://ollama.com/download" target="_blank" rel="noopener noreferrer">Ollama</a>, run <code>ollama pull qwen2.5:7b</code>, and set <code>OLLAMA_CONTEXT_LENGTH=16384</code> before starting Ollama. It only works when this web app runs on the same computer as Ollama. Extraction quality is lower than Gemini; check the quotes carefully.',
  ph_key:'Paste your key here',lbl_model:'Model (leave empty if unsure)',remember:'Remember key in this tab (cleared when the tab closes)',
  chk_btn:'Test key',chk_none:'not tested',chk_run:'testing...',chk_ok:'key works',chk_conn:'cannot connect',chk_err:'error',
  key_note:'The key only travels with your analysis request through this page\\'s connection. The server does not store it, log it or write it to disk. The contract text is sent to the AI provider you choose.',
  s2:'Upload the contract',drop_t:'Drag a file here or click to choose',drop_n:'.pdf with selectable text, or .txt (max 20 MB). Scanned image PDFs cannot be read yet.',
  lbl_inf:'Assumed yearly inflation, % (optional)',ph_inf:'e.g. 4',
  lang_note:'The report is written in the language selected at the top (VI/EN), whatever language the contract is in. Quotes from the contract stay in the contract\\'s original language.',
  go:'Analyze contract',go_run:'Analyzing... (may take a minute)',
  again:'← Analyze another file',print:'Print / save PDF',
  err_generic:'Something went wrong.',err_net:'Cannot reach the server.',
  switched:'Language changed. Analyze again to get the report in the new language.',
  r_cost:'TRUE COST',r_yr:'/year',r_cost_d:(tot,cur,real)=>'Yearly increase in what you pay (CAGR). Total commitment: '+tot+' '+cur+(real?'. After inflation: '+real:''),
  r_ret:'NET RETURN RECEIVED',r_ret_d:(g,real)=>'IRR after fees and tax. Before fees and tax: '+g+(real?'. After inflation: '+real:''),
  r_nc:'Cannot compute',r_nc_d:'The contract lacks the data needed to compute this.',
  r_dl:'DEADLINE TO GIVE NOTICE OF NON-RENEWAL',r_left:n=>n+' days left. Check how the contract counts days.',r_past:n=>n+' days ago. Check how the contract counts days.',
  r_dl_na:'Not determined',r_dl_na_d:'The contract lacks a maturity date or a notice period.',
  r_ar:'AUTO-RENEWAL',yes:'Yes',no:'No',unclear:'Unclear',r_term:n=>'Renewal term: '+n+' months. ',r_unil:'Issuer can change terms unilaterally: ',
  h_sched:'Amount payable per period',w_uneven:'The increase is not the same each period, so CAGR is only an average; see each period above.',
  h_plain:'Plain-language explanation',e_ret:'About the return / cost',e_ar:'About auto-renewal',e_pay:'About automatic payment',
  h_ev:'Quotes from the contract (evidence)',n_ev:'Quotes are kept in the contract\\'s original language.',
  h_legal:'Legal points worth noting',verify:'Ask a professional',h_neg:'Points you could raise with the other side (acceptance is not guaranteed)',eg:'Example wording: ',
  h_q:'Questions to ask the issuer',h_gap:'Missing or unclear information',tab:n=>'Contract '+n,
  foot:(p,m)=>'Analyzed with '+p+' · '+m+'. Results may differ with another provider or model.'
 }};
 let LANG='vi';
 try{const s=localStorage.getItem('ca_lang');LANG=(s==='vi'||s==='en')?s:((navigator.language||'').toLowerCase().startsWith('vi')?'vi':'en')}catch(_){}
 const t=k=>T[LANG][k];
 let reportLang=null;
 function applyLang(){
  document.documentElement.lang=LANG;
  document.querySelectorAll('[data-i]').forEach(e=>e.textContent=t(e.dataset.i)||'');
  document.querySelectorAll('[data-h]').forEach(e=>e.innerHTML=t(e.dataset.h)); // static strings from T only
  document.querySelectorAll('[data-ph]').forEach(e=>e.placeholder=t(e.dataset.ph));
  document.querySelectorAll('.lang button').forEach(b=>b.classList.toggle('on',b.dataset.lang===LANG));
  if($('fname')&&!($('file').files[0]))$('fname').textContent=t('drop_t');
  if($('go')&&!$('go').disabled)$('go').textContent=t('go');
  if($('chkres'))setChk(chkState);
  if($('model'))syncProv()}
 let chkState='none';
 function setChk(s,txt){chkState=s;const r=$('chkres');r.className='pill'+(s==='ok'?' ok':s==='bad'?' bad':'');r.textContent=s==='none'?t('chk_none'):s==='run'?t('chk_run'):s==='ok'?t('chk_ok'):(txt||t('chk_err'))}
 document.querySelectorAll('.lang button').forEach(b=>b.addEventListener('click',()=>{
  if(b.dataset.lang===LANG)return;LANG=b.dataset.lang;try{localStorage.setItem('ca_lang',LANG)}catch(_){}
  if($('out')&&!$('out').classList.contains('hide')&&reportLang!==LANG){$('out').classList.add('hide');$('setup').classList.remove('hide');applyLang();$('err').textContent=t('switched');return}
  applyLang()}));

 if($('setup')){
 const PRESET={gemini:'gemini-2.5-flash',openrouter:'google/gemini-2.5-flash',ollama:'qwen2.5:7b'};
 function prov(){return document.querySelector('input[name=provider]:checked').value}
 window.syncProv=function(){const p=prov();$('hint-gemini').classList.toggle('hide',p!=='gemini');$('hint-openrouter').classList.toggle('hide',p!=='openrouter');$('hint-ollama').classList.toggle('hide',p!=='ollama');$('keybox').classList.toggle('hide',p==='ollama');$('model').placeholder=PRESET[p]}
 document.querySelectorAll('input[name=provider]').forEach(r=>r.addEventListener('change',()=>{syncProv();setChk('none')}));
 try{const k=sessionStorage.getItem('ca_key');if(k){$('key').value=k;$('remember').checked=true}}catch(_){}
 $('remember').addEventListener('change',()=>{try{if(!$('remember').checked)sessionStorage.removeItem('ca_key')}catch(_){}});
 function remember(){try{if($('remember').checked)sessionStorage.setItem('ca_key',$('key').value)}catch(_){}}

 const drop=$('drop'),file=$('file');
 drop.addEventListener('click',()=>file.click());
 file.addEventListener('change',()=>{$('fname').textContent=file.files[0]?file.files[0].name:t('drop_t')});
 ['dragover','dragenter'].forEach(e=>drop.addEventListener(e,ev=>{ev.preventDefault();drop.classList.add('over')}));
 ['dragleave','drop'].forEach(e=>drop.addEventListener(e,ev=>{ev.preventDefault();drop.classList.remove('over')}));
 drop.addEventListener('drop',e=>{if(e.dataTransfer.files.length){file.files=e.dataTransfer.files;file.dispatchEvent(new Event('change'))}});

 function creds(){return {provider:prov(),api_key:$('key').value.trim(),model:$('model').value.trim(),lang:LANG}}
 $('chk').addEventListener('click',async()=>{
  setChk('run');$('chk').disabled=true;
  try{const res=await fetch('/api/check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(creds())});
   if(res.status===401){location.reload();return}
   const j=await res.json();
   if(res.ok){setChk('ok');remember()}else setChk('bad',j.error)
  }catch(_){setChk('bad',t('chk_conn'))}
  $('chk').disabled=false});

 const loc=()=>LANG==='vi'?'vi-VN':'en-US';
 const pct=x=>x==null?'—':(x*100).toFixed(2).replace('.',LANG==='vi'?',':'.')+'%';
 const num=x=>x==null?'—':Number(x).toLocaleString(loc(),{maximumFractionDigits:2});
 function tile(cls,k,v,d){const e=el('div','tile '+cls);e.append(el('div','k',k),el('div','v',v),el('div','d',d));return e}
 function list(items){const u=el('ul','plain');items.forEach(i=>u.append(el('li',null,i)));return u}

 function renderOne(c){
  const ext=c.extraction,m=c.metrics,a=c.advice,box=el('div');
  box.append(el('div','banner sum',a.plain_summary));
  const tiles=el('div','tiles');
  const pg=m.payment_growth,rt=m.returns||{},ar=m.auto_renewal||{};
  if(pg)tiles.append(tile('dark',t('r_cost'),pct(pg.cagr_nominal)+t('r_yr'),t('r_cost_d')(num(pg.total_commitment),ext.payments.currency||'',pg.real_cagr!=null?pct(pg.real_cagr):'')));
  else if(rt.computable)tiles.append(tile('dark',t('r_ret'),pct(rt.net_annual_return_irr)+t('r_yr'),t('r_ret_d')(pct(rt.gross_annual_return_irr),rt.real_net_return_after_inflation!=null?pct(rt.real_net_return_after_inflation):'')));
  else tiles.append(tile('dark',t('r_cost'),t('r_nc'),rt.reason||t('r_nc_d')));
  if(ar.notice_deadline){const n=ar.days_until_deadline;tiles.append(tile('',t('r_dl'),ar.notice_deadline,n>=0?t('r_left')(n):t('r_past')(-n)))}
  else tiles.append(tile('',t('r_dl'),t('r_dl_na'),t('r_dl_na_d')));
  const lab=v=>t(v==='yes'?'yes':v==='no'?'no':'unclear');
  tiles.append(tile('',t('r_ar'),lab(ext.auto_renewal.present),(ext.auto_renewal.renewal_term_months?t('r_term')(ext.auto_renewal.renewal_term_months):'')+t('r_unil')+lab(ext.auto_renewal.issuer_can_change_unilaterally)));
  box.append(tiles);

  const sch=ext.payments.schedule||[];
  if(sch.length>=2){
   box.append(el('h2',null,t('h_sched')));
   const bars=el('div','bars'),mx=Math.max(...sch.map(s=>s.amount))||1;
   sch.forEach((s,i)=>{const b=el('div','bar'),tr=el('div','tr'),fl=el('div','fl'+(i===sch.length-1?' last':''));
    fl.style.width=Math.max(2,s.amount/mx*100)+'%';tr.append(fl);
    const g=i>0&&sch[i-1].amount>0?' ('+(s.amount/sch[i-1].amount-1>=0?'+':'')+((s.amount/sch[i-1].amount-1)*100).toFixed(1).replace('.',LANG==='vi'?',':'.')+'%)':'';
    b.append(el('div','lb',s.period_label),tr,el('div','v',num(s.amount)+g));bars.append(b)});
   box.append(bars);
   if(pg&&!pg.uniform)box.append(el('div','warn',t('w_uneven')))
  }
  if(rt.computable&&rt.cagr_note)box.append(el('div','note',rt.cagr_note));

  box.append(el('h2',null,t('h_plain')));
  [[t('e_ret'),a.returns_explanation],[t('e_ar'),a.auto_renewal_explanation],[t('e_pay'),a.payment_explanation]].forEach(([h,x])=>{
   const d=el('details');d.append(el('summary',null,h),el('p',null,x));d.open=true;box.append(d)});

  const ev=[].concat(ext.financial.evidence||[],ext.auto_renewal.evidence||[],ext.payments.evidence||[]);
  if(ev.length){box.append(el('h2',null,t('h_ev')),el('div','note',t('n_ev')));
   ev.forEach(e=>{const q=el('div','quote','“'+e.quote+'”');if(e.clause_ref)q.append(el('small',null,e.clause_ref));box.append(q)})}

  if(a.legal_observations.length){box.append(el('h2',null,t('h_legal')));
   a.legal_observations.forEach(o=>{const i=el('div','item');i.append(el('h3',null,o.topic),el('div',null,o.what_the_contract_says),el('div','note',o.why_it_matters_plain_language));
    if(o.verify_with_professional)i.append(el('span','pill ok',t('verify')));box.append(i)})}
  if(a.negotiation_points.length){box.append(el('h2',null,t('h_neg')));
   a.negotiation_points.forEach(n=>{const i=el('div','item');i.append(el('h3',null,n.point_to_raise),el('div',null,n.reason),el('div','eg',t('eg')+n.example_wording));box.append(i)})}
  if(a.questions_for_issuer.length){box.append(el('h2',null,t('h_q')));box.append(list(a.questions_for_issuer))}
  if(a.information_gaps.length){box.append(el('h2',null,t('h_gap')));box.append(list(a.information_gaps))}
  return box}

 function render(j){
  reportLang=j.lang;
  const rep=$('rep'),tabs=$('tabs');rep.replaceChildren();tabs.replaceChildren();
  const views=j.contracts.map(renderOne);
  j.contracts.forEach((c,i)=>{const v=views[i];rep.append(v);
   const b=el('button',i===0?'on':'',c.extraction.contract_title||t('tab')(i+1));b.type='button';
   b.addEventListener('click',()=>{views.forEach((x,k)=>x.classList.toggle('hide',k!==i));[...tabs.children].forEach((x,k)=>x.classList.toggle('on',k===i))});
   if(j.contracts.length>1)tabs.append(b);if(i>0)v.classList.add('hide')});
  rep.append(el('div','disc',j.disclaimer),el('div','note',t('foot')(j.provider,j.model)));
  $('setup').classList.add('hide');$('out').classList.remove('hide');window.scrollTo(0,0)}
 $('again').addEventListener('click',()=>{$('out').classList.add('hide');$('setup').classList.remove('hide')});
 $('print').addEventListener('click',()=>window.print());

 $('f').addEventListener('submit',async e=>{
  e.preventDefault();$('err').textContent='';const go=$('go');go.disabled=true;go.textContent=t('go_run');
  try{const fd=new FormData($('f'));const c=creds();fd.append('provider',c.provider);fd.append('api_key',c.api_key);fd.append('model',c.model);fd.append('lang',LANG);
   const r=await fetch('/analyze',{method:'POST',body:fd});
   if(r.status===401){location.reload();return}
   const j=await r.json();
   if(!r.ok)$('err').textContent=j.error||t('err_generic');else{remember();render(j)}
  }catch(_){$('err').textContent=t('err_net')}
  go.disabled=false;go.textContent=t('go')});
 }
 applyLang();
 </script>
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
        return page("err_lock"), 429
    want = USERS.get(user, "") if USERS else PASSWORD
    got = request.form.get("password", "")
    if want and hmac.compare_digest(got.encode(), want.encode()):
        session["ok"] = True
        _fails.pop(key, None)
        return redirect("/")
    if len(_fails) < 10000:
        n += 1
        _fails[key] = (n, time.time() + 60 if n >= 5 else 0)
    return page("err_acct" if USERS else "err_pw"), 401


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/")


MSG = {
    "vi": {
        "login": "Vui lòng đăng nhập.", "auth": "Key không hợp lệ hoặc không có quyền dùng mô hình này.",
        "rate": "Key đã hết hạn mức hoặc bị giới hạn tốc độ. Chờ một lúc hoặc kiểm tra gói của bạn.",
        "nomodel": "Không tìm thấy mô hình này ở nhà cung cấp. Kiểm tra lại tên mô hình.",
        "conn": "Không kết nối được tới nhà cung cấp AI.", "fail": "Phân tích thất bại: ",
        "upstream": "Nhà cung cấp AI báo lỗi máy chủ (quá tải hoặc tạm ngưng). Thử lại sau 1–2 phút, hoặc đổi mô hình/nhà cung cấp. Mã lỗi: ",
        "cfg": "Thiếu hoặc sai thông tin kết nối AI: ", "nofile": "Hãy chọn một tệp trước.",
        "ftype": "Chỉ hỗ trợ tệp .pdf hoặc .txt.", "infl": "Lạm phát phải là một số.",
        "Unknown provider": "Nhà cung cấp không hợp lệ", "API key looks invalid": "Key có vẻ không hợp lệ",
        "Model name has invalid characters": "Tên mô hình có ký tự không hợp lệ",
        "PDF is larger than 20MB": "Tệp PDF lớn hơn 20 MB",
        "No readable text in this PDF (probably a scan). Use a text-based PDF or a .txt copy.":
            "PDF này không có chữ đọc được (có thể là bản scan). Hãy dùng PDF có chữ hoặc bản .txt.",
    },
    "en": {
        "login": "Please sign in.", "auth": "The key is invalid or not allowed to use this model.",
        "rate": "The key is out of quota or rate-limited. Wait a moment or check your plan.",
        "nomodel": "This model was not found at the provider. Check the model name.",
        "conn": "Cannot reach the AI provider.", "fail": "Analysis failed: ",
        "upstream": "The AI provider reported a server error (overloaded or temporarily down). Retry in 1-2 minutes, or change model/provider. Error code: ",
        "cfg": "Missing or invalid AI connection details: ", "nofile": "Choose a file first.",
        "ftype": "Only .pdf or .txt files are supported.", "infl": "Inflation must be a number.",
    },
}


def m(lang: str, key: str) -> str:
    """Server message in `lang`; an unknown key (e.g. an English ValueError text) falls back to itself."""
    return MSG[lang].get(key, key)


def friendly(e: Exception, cfg, lang: str = "en") -> tuple:
    """(message, http status); the key is never echoed back."""
    if isinstance(e, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return m(lang, "auth"), 400
    if isinstance(e, openai.RateLimitError):
        return m(lang, "rate"), 429
    if isinstance(e, openai.NotFoundError):
        return m(lang, "nomodel"), 400
    if isinstance(e, (openai.APIConnectionError, openai.APITimeoutError)):
        return m(lang, "conn"), 502
    if isinstance(e, openai.APIStatusError) and e.status_code >= 500:
        body = ca.scrub(str(getattr(e, "body", "") or ""), cfg)[:200]
        return m(lang, "upstream") + str(e.status_code) + (" · " + body if body else ""), 502
    return m(lang, "fail") + ca.scrub(str(e), cfg)[:300], 500


def read_cfg(src):
    if HOSTED and src.get("provider") == "ollama":
        raise ValueError("Unknown provider")  # Ollama only makes sense on the user's own machine
    return ca.make_config(src.get("provider", ""), src.get("api_key", ""), src.get("model", ""))


@app.post("/api/check")
def check():
    src = request.get_json(silent=True) or {}
    lang = ca.norm_lang(src.get("lang"))
    if not (OPEN or session.get("ok")):
        return jsonify(error=m(lang, "login")), 401
    try:
        cfg = read_cfg(src)
    except ValueError as e:
        return jsonify(error=m(lang, str(e))), 400
    try:
        ca.get_client(cfg, timeout=25, retries=0).chat.completions.create(  # fail fast: Render cuts requests near 100 s
            model=cfg.model, max_tokens=5, messages=[{"role": "user", "content": "ping"}])
    except Exception as e:
        # the key is scrubbed; Render's Logs tab shows this line
        print("Key check failed:", cfg.label, cfg.model, type(e).__name__, ca.scrub(str(e), cfg)[:300], file=sys.stderr)
        msg, code = friendly(e, cfg, lang)
        return jsonify(error=msg), code
    return jsonify(ok=True)


@app.post("/analyze")
def analyze():
    lang = ca.norm_lang(request.form.get("lang"))
    if not (OPEN or session.get("ok")):
        return jsonify(error=m(lang, "login")), 401
    try:
        cfg = read_cfg(request.form)
    except ValueError as e:
        return jsonify(error=m(lang, "cfg") + m(lang, str(e))), 400
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error=m(lang, "nofile")), 400
    suffix = Path(f.filename).suffix.lower()
    if suffix not in (".pdf", ".txt"):
        return jsonify(error=m(lang, "ftype")), 400
    try:
        raw = request.form.get("inflation", "").strip()
        inflation = float(raw.replace(",", ".")) / 100 if raw else None
    except ValueError:
        return jsonify(error=m(lang, "infl")), 400

    try:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ("contract" + suffix)  # fixed name: the uploaded filename is never used
            f.save(path)
            try:
                text = ca.load_content(path)
            except ValueError as e:
                return jsonify(error=m(lang, str(e))), 400
        out = []
        for ext in ca.extract(text, cfg, lang):
            metrics = ca.localize_metrics(ca.compute_metrics(ext, inflation, date.today()), lang)
            out.append({"extraction": ext.model_dump(), "metrics": metrics, "advice": ca.advise(ext, metrics, cfg, lang)})
    except Exception as e:
        print("Analysis failed:", type(e).__name__, ca.scrub(str(e), cfg)[:300], file=sys.stderr)
        msg, code = friendly(e, cfg, lang)
        return jsonify(error=msg), code
    return jsonify(contracts=out, disclaimer=ca.DISCLAIMERS[lang], provider=cfg.label, model=cfg.model, lang=lang)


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
