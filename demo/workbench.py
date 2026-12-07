"""Role-based demonstration UI backed by live EDC and TTC calls. Explicitly created cloud demonstration contracts."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import live_walkthrough as edc
import consumer_admin
import role_auth
import ttc_test_client as ttc
from ttc_test_client import call,token,BASE
import json,threading,time,secrets,urllib.request,urllib.error
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
SESSION=Path('logs/workbench-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime()));SESSION.mkdir(parents=True,exist_ok=True)
NONCE=secrets.token_urlsafe(32);LOCK=threading.Lock()
STATE={'busy':False,'phase':'ready','contract':{},'records':[],'events':[],'agreement':None,'transfer':None,'exchange':None,'bytes':0,'receipt':None,'error':None,'denied':False,'access_time':None}
def log(message):
 if 'PASS' in message or message.startswith('{'):return
 with LOCK:STATE['events'].append({'time':time.strftime('%H:%M:%S',time.gmtime()),'text':message})
 (SESSION/'events.json').write_text(json.dumps(STATE['events'],ensure_ascii=False,indent=2))
edc.emit=log
CATALOG_LOCK=threading.RLock()
def selected_contract():
 current=consumer_admin.database({'action':'cloud_current'})
 cid=int(current['contract_id'] or 0)
 if cid!=ttc.CONTRACT_ID:
  ttc.CONTRACT_ID=cid;edc.CONTRACT_ID=cid
  edc.DATA.clear()
 return cid

def contract():
 cid=selected_contract()
 if cid:c=call('consumer','eligibility')
 else:c={'active':False,'missing':True,'contract_id':None,'product_id':101,'version_id':201,'provider_org_id':1,'applicant_org_id':2,'effective_at_epoch':None,'expired_at_epoch':None,'allowed_actions':[],'constraints':{}}
 with LOCK:STATE['contract']=c
 return c

def ensure_catalog():
 with CATALOG_LOCK:
  c=contract()
  if not c['active']:raise RuntimeError('請先到中介層建立新的雲端示範合約。')
  if 'asset' not in edc.DATA:
   edc.step1()
  return c

def receipts():
 exchange=STATE['exchange']
 if not exchange:return []
 req=urllib.request.Request(BASE+'/integration/index.php?action=exchange_reports&contract_id='+str(ttc.CONTRACT_ID)+'&exchange_id='+exchange,headers={'Authorization':'Bearer '+token('consumer')})
 with urllib.request.urlopen(req,timeout=15) as r:return json.load(r)['reports']
def access():
 with LOCK:STATE.update(busy=True,error=None,denied=False,phase='checking')
 try:
  c=contract();log('Consumer 向中介層取得合約資格：'+('有效' if c['active'] else '已終止或失效'))
  if edc.DATA.get('endpoint'):
   with LOCK:STATE['phase']='transferring'
   # Re-use the actual EDR so the data plane itself enforces revocation.
   req=urllib.request.Request(edc.DATA['endpoint'],headers={'Authorization':edc.DATA['auth']})
   with urllib.request.urlopen(req,timeout=45) as r:
    body=r.read();h=r.headers
   edc.DATA.update(body=body,exchange=h['X-Exchange-ID'],provider_process=h['X-EDC-Process-ID'],provider_agreement=h['X-EDC-Agreement-ID'])
   log('Data Plane 已回傳新一次資料，建立獨立交換識別')
  else:
   if not c['active']:
    with LOCK:STATE.update(error='目前沒有可用合約，請透過中介層重新申請與核准。',denied=True,phase='denied')
    log('中介層確認合約無效；未啟動新的資料取用')
    return
   with LOCK:STATE['phase']='negotiating'
   ensure_catalog();edc.step2()
   with LOCK:STATE.update(agreement=edc.DATA['agreement'],phase='transferring')
   edc.step3()
  records=json.loads(edc.DATA['body'])
  with LOCK:STATE.update(records=records,bytes=len(edc.DATA['body']),transfer=edc.DATA['transfer'],exchange=edc.DATA['exchange'],access_time=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),phase='auditing')
  edc.step4();reports=receipts()
  with LOCK:STATE.update(receipt={'status':'MATCHED','reports':reports},phase='delivered')
  log('中介層已比對雙方回報：內容與傳輸量一致')
 except urllib.error.HTTPError as e:
  with LOCK:STATE.update(error=('合約已終止，Provider 的資料傳輸服務拒絕這次取用。' if not STATE['contract'].get('active') else '資料取用未獲授權，請重新確認合約或資料取用憑證。') if e.code==403 else '資料取用失敗，HTTP '+str(e.code),denied=e.code==403,phase='denied' if e.code==403 else 'error')
  log('Data Plane 實際回應 HTTP '+str(e.code)+'；本次沒有傳回新的事件資料')
 except Exception as e:
  with LOCK:STATE.update(error=type(e).__name__+': '+str(e),phase='error')
  log('操作發生錯誤，未宣告完成')
 finally:
  with LOCK:STATE['busy']=False
  (SESSION/'result.json').write_text(json.dumps({k:v for k,v in STATE.items() if k!='records'},ensure_ascii=False,indent=2))
def lifecycle(terminate):
 with LOCK:
  if STATE['busy']:raise RuntimeError('請等待目前作業完成')
  STATE['busy']=True
 try:
  if terminate:
   c=contract()
   if c.get('missing'):raise RuntimeError('目前沒有可終止的雲端示範合約。')
   consumer_admin.database({'action':'cloud_terminate','contract_id':c['contract_id']})
   # Keep the old EDR so the next access demonstrates actual Data Plane denial.
  else:
   created=consumer_admin.database({'action':'cloud_create'})
   edc.DATA.clear()
   with LOCK:STATE.update(phase='ready',agreement=None,transfer=None,exchange=None,records=[],bytes=0,receipt=None,error=None,denied=False,access_time=None)
  c=contract()
  log('雲端示範合約 #'+str(c['contract_id'])+('：已終止' if terminate else '：已建立／選用有效合約，取用時重新協商'))
  return c
 finally:
  with LOCK:STATE['busy']=False
class Handler(BaseHTTPRequestHandler):
 def send(self,data,kind='application/json',status=200):
  if isinstance(data,(dict,list)):data=json.dumps(data,ensure_ascii=False).encode()
  elif isinstance(data,str):data=data.encode()
  self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def user(self):return role_auth.current(self.headers.get('Cookie'))
 def allowed(self,u,method,path):
  common={'/','/api/me','/api/workflow','/api/metadata/catalog','/catalog','/catalog/'}
  if method=='GET':
   if path in common:return True
   if path in ('/api/consumers','/api/providers','/admin/consumers','/admin/consumers/'):return u['role']=='intermediary'
   if path in ('/api/state','/api/contract'):return u['role']=='intermediary' or u['machine_id'] in (11,22)
   if path=='/api/provider':return u['role']=='intermediary' or u['machine_id'] in (11,22)
   if path=='/api/catalog':return u['role']=='intermediary' or u['machine_id'] in (11,22)
  if method=='POST':
   if path in ('/api/workflow','/api/logout'):return True
   if path=='/api/consumers':return u['role']=='intermediary'
   if path=='/api/access':return u['role']=='consumer' and u['machine_id']==22
  return False
 def workflow(self,u,payload=None):
  if payload is None:
   catalog=consumer_admin.database({'action':'catalog_list'})
   if u['role']=='intermediary':return dict(catalog=catalog['items'],**consumer_admin.database({'action':'request_queue'}),**consumer_admin.database({'action':'all_contracts'}))
   act='provider_requests' if u['role']=='provider' else 'contract_requests'
   result=consumer_admin.database({'action':'role_machine','role':u['role'],'machine_id':u['machine_id'],'_actor':u['username'],'payload':{'action':act}})
   return dict(catalog=catalog['items'],**result)
  action=payload.get('action')
  if u['role']=='intermediary':
   if action not in ('review_request','terminate_contract','create_login'):raise PermissionError('此操作不屬於中介層權限')
   if action=='create_login':
    role=payload.get('role');mid=int(payload.get('machine_id',0))
    if role not in ('consumer','provider'):raise ValueError('只能建立 Provider 或 Consumer 帳號')
    consumer_admin.database({'action':'identity_role','role':role,'machine_id':mid})
    return role_auth.create(payload.get('username',''),role,mid)
   return consumer_admin.action(dict(payload,_actor=u['username']))
  expected='provider_decision' if u['role']=='provider' else 'contract_request'
  if action!=expected:raise PermissionError('登入角色不允許此操作')
  return consumer_admin.database({'action':'role_machine','role':u['role'],'machine_id':u['machine_id'],'_actor':u['username'],'payload':payload})
 def do_GET(self):
  if self.path=='/login':return self.send(role_auth.LOGIN,'text/html; charset=utf-8')
  u=self.user()
  if not u:
   if self.path.startswith('/api/'):return self.send({'error':'請先登入'},status=401)
   self.send_response(303);self.send_header('Location','/login');self.end_headers();return
  if not self.allowed(u,'GET',self.path):return self.send({'error':'此帳號無權存取'},status=403)
  if self.path=='/api/me':return self.send(u)
  if self.path=='/api/workflow':
   try:return self.send(self.workflow(u))
   except (ValueError,RuntimeError) as e:return self.send({'error':str(e)},status=400)

  if self.path=='/':return self.send(Path(__file__).with_name('workbench.html').read_text().replace('__TOKEN__',NONCE),'text/html; charset=utf-8')
  if self.path in ('/admin/consumers','/admin/consumers/'):
   return self.send(Path(__file__).with_name('consumer-admin.html').read_text().replace('__TOKEN__',NONCE),'text/html; charset=utf-8')
  if self.path in ('/catalog','/catalog/'):
   return self.send(Path(__file__).with_name('catalog.html').read_text(),'text/html; charset=utf-8')
  if self.path=='/api/metadata/catalog':return self.send(consumer_admin.action({'action':'catalog_list'}))
  if self.path=='/api/providers':return self.send(consumer_admin.action({'action':'list_providers'}))
  if self.path=='/api/consumers':return self.send(consumer_admin.action({'action':'list'}))
  if self.path=='/api/state':
   with LOCK:s=json.loads(json.dumps(STATE))
   return self.send(s)
  if self.path in ('/api/provider','/api/catalog'):
   try:
    c=contract()
    if not c['active']:return self.send({'asset_id':None,'found':True,'available':False,'name':'TMS 交通事件（商品保留，請先建立合約）','contract':c})
    ensure_catalog()
    if self.path=='/api/provider':
     a=edc.request(edc.PROVIDER,'/v3/assets/'+edc.DATA['asset'])
     return self.send({'asset_id':a['@id'],'found':True,'available':True,'name':'TMS traffic incidents','contract':c})
    catalog=edc.request(edc.CONSUMER,'/v3/catalog/request',{'@context':edc.CTX,'@type':'CatalogRequest','counterPartyId':'urn:connector:provider','counterPartyAddress':edc.DSP,'protocol':'dataspace-protocol-http'})
    datasets=edc.field(catalog,'dataset',[]);datasets=datasets if isinstance(datasets,list) else [datasets]
    found=next((d for d in datasets if d.get('@id')==edc.DATA['asset']),None)
    return self.send({'asset_id':edc.DATA['asset'],'found':found is not None,'available':found is not None,'name':'TMS traffic incidents','contract':c})
   except Exception as e:return self.send({'error':str(e)},status=502)
  if self.path=='/api/contract':return self.send(contract())
  if self.path=='/recording.webm' and (SESSION/'operation.webm').exists():return self.send((SESSION/'operation.webm').read_bytes(),'video/webm')
  return self.send({},status=404)
 def do_POST(self):
  if self.path=='/api/login':
   try:
    size=int(self.headers.get('Content-Length','0'))
    if size>4096:raise ValueError('Request too large')
    p=json.loads(self.rfile.read(size));token,u=role_auth.login(str(p.get('username','')),str(p.get('password','')),self.client_address[0])
    data=json.dumps(u).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.send_header('Set-Cookie','workbench_session='+token+'; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=28800');self.end_headers();self.wfile.write(data);return
   except (ValueError,PermissionError) as e:return self.send({'error':str(e)},status=401)
  u=self.user()
  if not u:return self.send({'error':'請先登入'},status=401)
  if not self.allowed(u,'POST',self.path):return self.send({'error':'此帳號無權操作'},status=403)
  if not secrets.compare_digest(self.headers.get('X-Demo-Token',''),NONCE):return self.send({},status=403)
  size=int(self.headers.get('Content-Length','0'))
  if size>100*1024*1024:return self.send({},status=413)
  body=self.rfile.read(size)
  if self.path=='/api/logout':
   role_auth.logout(self.headers.get('Cookie'));return self.send({'logged_out':True})
  if self.path=='/api/workflow':
   try:return self.send(self.workflow(u,json.loads(body)))
   except PermissionError as e:return self.send({'error':str(e)},status=403)
   except (ValueError,RuntimeError) as e:return self.send({'error':str(e)},status=400)
  if self.path=='/api/consumers':
   try:
    payload=json.loads(body)
    if payload.get('action') not in ('list','list_providers','enroll','enroll_provider','enable','disable','metadata_queue','catalog_list','review_metadata'):return self.send({'error':'合約請至統一中介層流程管理，禁止直接授權'},status=403)
    return self.send(consumer_admin.action(dict(payload,_actor=u['username'])))
   except (ValueError,RuntimeError) as e:return self.send({'error':str(e)},status=400)
  if self.path=='/api/access':
   with LOCK:
    if STATE['busy']:return self.send({'error':'已有取用作業進行中'},status=409)
    STATE['busy']=True
   threading.Thread(target=access,daemon=True).start();return self.send({'started':True})
  if self.path in ['/api/terminate','/api/reset']:
   try:return self.send(lifecycle(self.path.endswith('terminate')))
   except RuntimeError as e:return self.send({'error':str(e)},status=409)
  if self.path=='/recording':
   (SESSION/'operation.webm').write_bytes(body);return self.send({'saved':True})
  return self.send({},status=404)
 def log_message(self,*args):pass
if __name__=='__main__':
 consumer_admin.restore_catalog()
 contract();log('工作台已就緒；Consumer 申請、Provider 確認、中介層核准。')
 ThreadingHTTPServer(('127.0.0.1',8082),Handler).serve_forever()
