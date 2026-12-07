"""Authenticated HTTP transport for native EDC, with per-machine callback mailboxes.

The gateway authenticates TTC-signed identity tokens before admitting DSP traffic.
Native mock IAM exists only behind this boundary; caller identity is overwritten
from the verified platform identity. Management/control APIs are never routed.
"""
import base64
import hashlib
import json
import queue
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PUBLIC_HOST='consumer.104.199.194.198.sslip.io'
DB=Path('/opt/tms-edc/logs/consumer-gateway.sqlite')
LOCK=threading.RLock()
SESSIONS={}
PENDING={}
MAX_BODY=32*1024*1024

def upstream(url,method='GET',body=None,headers=None,timeout=35):
    request=urllib.request.Request(url,data=body,method=method,headers=headers or {})
    # No redirects: no token forwarding to arbitrary destinations.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):return None
    opener=urllib.request.build_opener(NoRedirect)
    try:r=opener.open(request,timeout=timeout)
    except urllib.error.HTTPError as e:r=e
    with r:return r.status,dict(r.headers),r.read(32*1024*1024)

def platform(path,method='GET',body=None,auth=None,content='application/json'):
    headers={'Host':PUBLIC_HOST,'Content-Type':content}
    if auth:headers['Authorization']=auth
    return upstream('http://127.0.0.1:8088'+path,method,body,headers)

def identity(auth):
    if not auth or not auth.startswith('Bearer '):raise PermissionError('Identity token required')
    status,_,body=platform('/integration/index.php?action=identity',auth=auth)
    if status!=200:raise PermissionError('Identity is invalid or disabled')
    who=json.loads(body)
    if int(who['machine_id'])<=22:raise PermissionError('Use an enrolled external consumer identity')
    return who

def fieldname(key):return re.split(r'[:/#]',key)[-1]

def check_callbacks(obj,expected):
    if isinstance(obj,dict):
        for key,value in obj.items():
            if fieldname(key)=='callbackAddress' and value!=expected:
                raise PermissionError('Callback must belong to this machine')
            check_callbacks(value,expected)
    elif isinstance(obj,list):
        for value in obj:check_callbacks(value,expected)

def remember_tokens(obj,machine):
    if isinstance(obj,dict):
        # DSP represents endpoint properties as name/value objects, not only maps.
        names={fieldname(k):v for k,v in obj.items()}
        if isinstance(names.get('name'),str) and fieldname(names['name'])=='authorization' and isinstance(names.get('value'),str):
            remember_tokens({'authorization':names['value']},machine)
        for key,value in obj.items():
            if fieldname(key)=='authorization' and isinstance(value,dict):
                value=value.get('@value')
            if fieldname(key)=='authorization' and isinstance(value,str):
                digest=hashlib.sha256(value.encode()).hexdigest()
                with sqlite3.connect(DB) as db:
                    db.execute('INSERT OR IGNORE INTO edrs VALUES (?,?)',(digest,machine))
            remember_tokens(value,machine)
    elif isinstance(obj,list):
        for item in obj:remember_tokens(item,machine)

def owns_edr(value,machine):
    with sqlite3.connect(DB) as db:
        row=db.execute('SELECT machine FROM edrs WHERE digest=?',(hashlib.sha256(value.encode()).hexdigest(),)).fetchone()
    return row is not None and row[0]==machine

class Handler(BaseHTTPRequestHandler):
    def reply(self,status,body=b'',headers=None):
        if not isinstance(body,bytes):body=json.dumps(body).encode()
        self.send_response(status)
        for key,value in (headers or {}).items():
            if key.lower() in ('content-type','x-exchange-id','x-edc-process-id','x-edc-agreement-id'):
                self.send_header(key,value)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass

    def read_body(self):
        if self.headers.get('Transfer-Encoding'):raise ValueError('Chunked request not supported')
        sizes=self.headers.get_all('Content-Length',[])
        if len(sizes)>1:raise ValueError('Ambiguous length')
        size=int(sizes[0]) if sizes else 0
        if not 0<=size<=MAX_BODY:raise ValueError('Request too large')
        self.connection.settimeout(65)
        return self.rfile.read(size)

    def do_GET(self):self.handle_request()
    def do_POST(self):self.handle_request()

    def handle_request(self):
        try:
            body=self.read_body()
            path=urllib.parse.urlsplit(self.path).path
            if '%' in path or '..' in path or '\\' in path:raise ValueError('Invalid path')
            if path.startswith('/callback/'):
                # Caddy never forwards this path; it is only reachable on loopback.
                if self.headers.get('X-Forwarded-For'):raise PermissionError('Private callback')
                return self.callback(path,body)
            if path=='/auth/token.php' and self.command=='POST':
                return self.reply(*self.reorder(platform(path,'POST',body,content='application/x-www-form-urlencoded')))
            who=identity(self.headers.get('Authorization'));machine=int(who['machine_id'])
            if path=='/integration/index.php':
                query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if query.get('action',[''])[0] not in ('identity','eligibility','exchange_reports','audit','provider_lookup','provider_contracts','catalog','metadata_submit','metadata_submissions','contract_request','contract_requests','provider_requests','provider_decision'):
                    raise PermissionError('Unsupported platform action')
                return self.reply(*self.reorder(platform(self.path,self.command,body if self.command=='POST' else None,self.headers['Authorization'])))
            if path=='/relay/claim' and self.command=='POST':
                with LOCK:
                    old=SESSIONS.get(machine)
                    if old and old['until']>time.monotonic():return self.reply(409,{'error':'This machine identity is already running. Use a separate enrollment for each installation.'})
                    session={'id':secrets.token_urlsafe(24),'until':time.monotonic()+60,'queue':queue.Queue(maxsize=64)}
                    SESSIONS[machine]=session
                return self.reply(200,{'session':session['id']})
            if path.startswith('/relay/'):
                with LOCK:
                    session=SESSIONS.get(machine)
                    if not session or session['until']<time.monotonic() or not secrets.compare_digest(self.headers.get('X-Relay-Session',''),session['id']):
                        raise PermissionError('Relay session expired')
                    session['until']=time.monotonic()+60
                if path=='/relay/poll' and self.command=='GET':
                    try:message=session['queue'].get(timeout=20)
                    except queue.Empty:message=None
                    return self.reply(200,{'message':message})
                if path=='/relay/respond' and self.command=='POST':
                    data=json.loads(body);rid=data.get('id')
                    with LOCK:
                        pending=PENDING.get((machine,rid))
                        if not pending:return self.reply(404,{'error':'Callback no longer pending'})
                        status=int(data['status']);payload=base64.b64decode(data['body'],validate=True)
                        if not 200<=status<=599 or len(payload)>24*1024*1024:raise ValueError('Invalid callback response')
                        pending['response']=(status,payload,{k:v for k,v in data.get('headers',{'Content-Type':data.get('content_type','application/json')}).items() if k.lower() in ('content-type','x-exchange-id','x-edc-process-id','x-edc-agreement-id')})
                        pending['event'].set()
                    return self.reply(200,{'accepted':True})
                if path=='/relay/release' and self.command=='POST':
                    with LOCK:SESSIONS.pop(machine,None)
                    return self.reply(200,{'released':True})
            remote=re.fullmatch(r'/providers/(\d+)(/protocol/.*)',path)
            if remote and self.command=='POST':
                if who.get('role')=='provider':raise PermissionError('Consumer role required')
                pid=int(remote[1]);suffix=remote[2]
                if not re.fullmatch(r'/protocol/(catalog/request|catalog/datasets/[^/]+|negotiations(?:/[^/]+(?:/[^/]+(?:/verification)?)?)?|transfers(?:/[^/]+(?:/[^/]+)?)?)',suffix):return self.reply(404)
                status,_,_=platform('/integration/index.php?action=provider_lookup&provider_machine_id='+str(pid),auth=self.headers['Authorization'])
                if status!=200:raise PermissionError('Provider is disabled')
                check_callbacks(json.loads(body),f'http://127.0.0.1:8083/callback/{machine}/protocol')
                native=json.dumps({'clientId':who['participant_id'],'region':'external','audience':'urn:connector:provider:'+str(pid)})
                return self.reply(*self.dispatch(pid,suffix,body,native,'POST'))
            cb=re.fullmatch(r'/provider-callback/(\d+)(/protocol/.*)',path)
            if cb and self.command=='POST':
                if who.get('role')!='provider':raise PermissionError('Provider role required')
                target=int(cb[1]);native=json.dumps({'clientId':who['participant_id'],'region':'external','audience':'urn:connector:consumer:'+str(target)})
                self.remember_external(json.loads(body),target,machine)
                return self.reply(*self.dispatch(target,cb[2],body,native,'POST'))
            if path.startswith('/provider/protocol') and self.command=='POST':
                suffix=path[len('/provider'):]
                if not re.fullmatch(r'/protocol/(catalog/request|catalog/datasets/[^/]+|negotiations(?:/[^/]+(?:/[^/]+(?:/verification)?)?)?|transfers(?:/[^/]+(?:/[^/]+)?)?)',suffix):
                    return self.reply(404)
                data=json.loads(body)
                check_callbacks(data,f'http://127.0.0.1:8083/callback/{machine}/protocol')
                native_auth=json.dumps({'clientId':who['participant_id'],'region':'external','audience':'urn:connector:provider'})
                result=upstream('http://127.0.0.1:19194'+suffix,'POST',body,{'Authorization':native_auth,'Content-Type':'application/json'})
                return self.reply(*self.reorder(result))
            if path=='/data/public' and self.command=='GET':
                edr=self.headers.get('X-EDC-Authorization','')
                if not owns_edr(edr,machine):raise PermissionError('EDR does not belong to this machine')
                with sqlite3.connect(DB) as db:
                    route=db.execute('SELECT provider FROM provider_edrs WHERE digest=? AND consumer=?',(hashlib.sha256(edr.encode()).hexdigest(),machine)).fetchone()
                if route:
                    status,_,_=platform('/integration/index.php?action=provider_lookup&provider_machine_id='+str(route[0]),auth=self.headers['Authorization'])
                    if status!=200:raise PermissionError('Provider is disabled')
                    return self.reply(*self.dispatch(route[0],'/public',b'',edr,'GET'))
                result=upstream('http://127.0.0.1:19185/public','GET',headers={'Authorization':edr},timeout=60)
                return self.reply(*self.reorder(result))
            return self.reply(404)
        except PermissionError as e:self.reply(403,{'error':str(e)})
        except (ValueError,KeyError,TypeError,json.JSONDecodeError):self.reply(400,{'error':'Invalid request'})
        except Exception:self.reply(502,{'error':'Upstream unavailable'})

    @staticmethod
    def remember_external(obj,consumer,provider):
        remember_tokens(obj,consumer)
        def walk(value):
            if isinstance(value,dict):
                flat={fieldname(k):v for k,v in value.items()}
                token=flat.get('value') if fieldname(str(flat.get('name','')))=='authorization' else flat.get('authorization')
                if isinstance(token,dict):token=token.get('@value')
                if isinstance(token,str):
                    with sqlite3.connect(DB) as db:db.execute('INSERT OR IGNORE INTO provider_edrs VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),consumer,provider))
                for v in value.values():walk(v)
            elif isinstance(value,list):
                for v in value:walk(v)
        walk(obj)

    def dispatch(self,machine,path,body,authorization,method):
        with LOCK:
            session=SESSIONS.get(machine)
            if not session or session['until']<time.monotonic():return (503,b'{"error":"Connector offline"}',{'Content-Type':'application/json'})
            rid=secrets.token_hex(16);pending={'event':threading.Event(),'response':None};PENDING[(machine,rid)]=pending
            try:session['queue'].put_nowait({'id':rid,'path':path,'body':base64.b64encode(body).decode(),'authorization':authorization,'method':method})
            except queue.Full:
                PENDING.pop((machine,rid),None);return (503,b'',{})
        pending['event'].wait(55)
        with LOCK:PENDING.pop((machine,rid),None)
        return pending['response'] or (504,b'',{})

    @staticmethod
    def reorder(result):
        status,headers,body=result
        return status,body,headers

    def callback(self,path,body):
        match=re.fullmatch(r'/callback/(\d+)(/protocol/.*)',path)
        if not match or self.command!='POST':return self.reply(404)
        machine=int(match[1])
        try:auth=json.loads(self.headers.get('Authorization','{}').removeprefix('Bearer '))
        except ValueError:raise PermissionError('Invalid callback identity')
        if auth.get('clientId')!='urn:connector:provider':raise PermissionError('Only provider callbacks accepted')
        with LOCK:
            session=SESSIONS.get(machine)
            if not session or session['until']<time.monotonic():return self.reply(503)
            rid=secrets.token_hex(16)
            pending={'event':threading.Event(),'response':None}
            PENDING[(machine,rid)]=pending
            try:
                remember_tokens(json.loads(body),machine)
                session['queue'].put_nowait({'id':rid,'path':match[2],'body':base64.b64encode(body).decode(),'authorization':self.headers.get('Authorization','')})
            except Exception:
                PENDING.pop((machine,rid),None)
                raise
        pending['event'].wait(55)
        with LOCK:PENDING.pop((machine,rid),None)
        if pending['response']:return self.reply(*pending['response'])
        return self.reply(504)

    def log_message(self,*args):pass

if __name__=='__main__':
    with sqlite3.connect(DB) as db:
        db.execute('CREATE TABLE IF NOT EXISTS edrs(digest TEXT PRIMARY KEY,machine INTEGER NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS provider_edrs(digest TEXT PRIMARY KEY,consumer INTEGER NOT NULL,provider INTEGER NOT NULL)')
    DB.chmod(0o600)
    ThreadingHTTPServer(('127.0.0.1',8083),Handler).serve_forever()
