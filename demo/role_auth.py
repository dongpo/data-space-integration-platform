"""Role-bound login sessions; credentials live outside the web root."""
import hashlib,hmac,json,secrets,time,threading,os
from pathlib import Path
from http.cookies import SimpleCookie
PATH=Path(os.environ.get('WORKBENCH_USERS','/opt/tms-edc/auth/workbench-users.json'))
LOCK=threading.RLock(); SESSIONS={}; ATTEMPTS={}
def digest(password,salt):return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def entry(password,role,machine_id):
 salt=secrets.token_hex(16);return dict(salt=salt,hash=digest(password,salt),role=role,machine_id=machine_id,enabled=True)
def users():return json.loads(PATH.read_text())
def public(username,u):return dict(username=username,role=u['role'],machine_id=u['machine_id'])
def login(username,password,ip):
 with LOCK:
  now=time.time();key=(ip,username);tries=[t for t in ATTEMPTS.get(key,[]) if t>now-300];ATTEMPTS[key]=tries
  if len(tries)>=8:raise PermissionError('登入失敗次數過多，請五分鐘後再試')
  u=users().get(username);salt=u['salt'] if u else '00'*16;actual=digest(password,salt)
  if not u or not u.get('enabled') or not hmac.compare_digest(actual,u['hash']):tries.append(now);raise PermissionError('帳號或密碼不正確')
  ATTEMPTS.pop(key,None);token=secrets.token_urlsafe(40);SESSIONS[token]=(username,now+8*3600);return token,public(username,u)
def current(cookie):
 try:c=SimpleCookie();c.load(cookie or '');token=c['workbench_session'].value
 except Exception:return None
 with LOCK:
  pair=SESSIONS.get(token)
  if not pair or pair[1]<time.time():SESSIONS.pop(token,None);return None
  u=users().get(pair[0])
  return public(pair[0],u) if u and u.get('enabled') else None
def logout(cookie):
 try:c=SimpleCookie();c.load(cookie or '');token=c['workbench_session'].value
 except Exception:return
 with LOCK:SESSIONS.pop(token,None)
def create(username,role,machine_id):
 import re
 if not re.fullmatch('[A-Za-z0-9_.-]{3,64}',username) or role not in ('provider','consumer'):raise ValueError('帳號格式或角色錯誤')
 with LOCK:
  allusers=users()
  if username in allusers:raise ValueError('帳號已存在')
  password=secrets.token_urlsafe(20);allusers[username]=entry(password,role,machine_id)
  tmp=PATH.with_suffix('.tmp');tmp.write_text(json.dumps(allusers));tmp.chmod(0o600);tmp.replace(PATH)
  return dict(username=username,password=password,role=role,machine_id=machine_id)
LOGIN='''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>登入資料空間工作平台</title><style>body{font:17px system-ui;background:#f2f5f8;color:#183047;margin:12vh auto;max-width:440px;padding:24px}form{background:white;padding:30px;border-radius:16px}input,button{box-sizing:border-box;display:block;width:100%;padding:12px;margin:12px 0}button{background:#164e63;color:white;border:0;border-radius:8px}#error{color:#a22}</style><h1>資料空間工作平台</h1><p>使用自己的 Consumer、Provider 或中介層管理帳號登入。</p><form id="login"><label>帳號<input name="username" autocomplete="username" required></label><label>密碼<input name="password" type="password" autocomplete="current-password" required></label><button>登入</button><p id="error" role="alert"></p></form><script>document.querySelector('form').onsubmit=async e=>{e.preventDefault();let v=Object.fromEntries(new FormData(e.target));let r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(v)});let j=await r.json();if(r.ok)location.href='/';else document.querySelector('#error').textContent=j.error;};</script></html>'''
