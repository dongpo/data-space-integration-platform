#!/usr/bin/env python3
"""Portable native EDC Consumer with its own RSA identity and outbound HTTPS transport."""
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

ROOT=Path(__file__).resolve().parent
NS='https://w3id.org/edc/v0.0.1/ns/'
CTX={'@vocab':NS,'odrl':'http://www.w3.org/ns/odrl/2/','dcat':'http://www.w3.org/ns/dcat#','dct':'http://purl.org/dc/terms/'}
DSP='http://localhost:19194/protocol'

def b64(data):return base64.urlsafe_b64encode(data).decode().rstrip('=')
def private_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2));path.chmod(0o600)
def field(obj,key,default=None):
    return next((v for k,v in obj.items() if k==key or k.endswith(':'+key) or k.endswith('/'+key) or k.endswith('#'+key)),default)
def raw(url,method='GET',body=None,headers=None,timeout=65):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):return None
    req=urllib.request.Request(url,data=body,method=method,headers=headers or {})
    try:r=urllib.request.build_opener(NoRedirect).open(req,timeout=timeout)
    except urllib.error.HTTPError as e:r=e
    with r:return r.status,dict(r.headers),r.read()

class Client:
    def __init__(self,folder):
        self.folder=folder;self.cfg=json.loads((folder/'config.json').read_text())
        self.gateway=self.cfg['gateway'].rstrip('/')
        parts=urllib.parse.urlsplit(self.gateway)
        if parts.scheme!='https' or parts.username or parts.query or parts.fragment:raise ValueError('Gateway must use HTTPS')
        self.state=folder/'state';self.state.mkdir(exist_ok=True);self.state.chmod(0o700)
        self.key=self.state/'identity.pem';self.lock=threading.Lock();self.cached=None;self.expires=0
    def token(self):
        with self.lock:
            if self.cached and time.time()<self.expires-60:return self.cached
            now=int(time.time());cid=self.cfg['client_id']
            claims={'iss':cid,'sub':cid,'aud':self.gateway+'/auth/token','iat':now,'exp':now+300,'jti':str(uuid.uuid4())}
            unsigned=b64(b'{"alg":"RS256","typ":"JWT"}')+'.'+b64(json.dumps(claims).encode())
            sig=subprocess.check_output(['openssl','dgst','-sha256','-sign',str(self.key)],input=unsigned.encode())
            body=urllib.parse.urlencode({'grant_type':'client_credentials','client_id':cid,'client_assertion_type':'urn:ietf:params:oauth:client-assertion-type:jwt-bearer','client_assertion':unsigned+'.'+b64(sig)}).encode()
            code,_,result=raw(self.gateway+'/auth/token.php','POST',body,{'Content-Type':'application/x-www-form-urlencoded'})
            if code!=200:raise RuntimeError('Machine authentication rejected (HTTP '+str(code)+')')
            result=json.loads(result);self.cached=result['access_token'];self.expires=now+int(result.get('expires_in',3600))
            return self.cached
    def call(self,path,data=None,headers=None):
        h={'Authorization':'Bearer '+self.token(),'Content-Type':'application/json'};h.update(headers or {})
        code,rh,body=raw(self.gateway+path,'GET' if data is None else 'POST',None if data is None else json.dumps(data).encode(),h)
        if not 200<=code<300:raise RuntimeError(path.split('?')[0]+' rejected (HTTP '+str(code)+')')
        return json.loads(body) if body else {}
    def management(self,path,data=None):
        key=(self.state/'management-key').read_text()
        port=int(self.cfg.get('base_port',39191))+2
        code,_,body=raw(f'http://127.0.0.1:{port}/management'+path,'GET' if data is None else 'POST',None if data is None else json.dumps(data).encode(),{'X-Api-Key':key,'Content-Type':'application/json'},30)
        if not 200<=code<300:raise RuntimeError('Local EDC '+path+' returned HTTP '+str(code))
        return json.loads(body)
    def wait(self,path,expected):
        deadline=time.monotonic()+150
        while time.monotonic()<deadline:
            obj=self.management(path);state=field(obj,'state')
            if state==expected:return
            if state in ('TERMINATED','ERROR'):
                detail=self.management(path.removesuffix('/state'))
                raise RuntimeError('Native EDC rejected operation: '+state+'; '+str(field(detail,'errorDetail','No detail')))
            time.sleep(1)
        raise RuntimeError('Native EDC timed out waiting for '+expected)

def initialize(folder,name):
    state=folder/'state';state.mkdir(parents=True,exist_ok=True);state.chmod(0o700)
    key=state/'identity.pem'
    if key.exists():raise RuntimeError('Identity already exists; use its existing enrollment.json')
    subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:3072','-out',str(key)],check=True,capture_output=True)
    key.chmod(0o600)
    pem=subprocess.check_output(['openssl','pkey','-in',str(key),'-pubout']).decode()
    private_json(folder/'enrollment.json',{'name':name,'public_key':pem})
    print('Created enrollment.json. Submit only that public-key file to the workbench. Private key stays in state/.')

def start(c):
    base=int(c.cfg.get('base_port',39191))
    proxy_port=int(c.cfg.get('proxy_port',19194))
    # Fail before launching anything if any listener is occupied.
    for port in [proxy_port,*range(base,base+5)]:
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            s.bind(('127.0.0.1',port))
    who=c.call('/integration/index.php?action=identity')
    if who['participant_id']!=c.cfg['participant_id']:raise RuntimeError('Registered identity/config mismatch')
    keyfile=c.state/'management-key'
    if not keyfile.exists():keyfile.write_text(secrets.token_urlsafe(32));keyfile.chmod(0o600)
    props={
        'edc.participant.id':c.cfg['participant_id'],'edc.hostname':'localhost',
        'edc.dsp.callback.address':f"http://127.0.0.1:8083/callback/{c.cfg['machine_id']}/protocol",
        'web.http.management.auth.type':'tokenbased','web.http.management.auth.key':keyfile.read_text(),
        'ttc.base.url':c.gateway,'ttc.client.id':c.cfg['client_id'],
        'ttc.private.key.path':str(c.key),'ttc.provider.participant.id':c.cfg['provider_id'],
        'ttc.provider.org.id':'1','ttc.consumer.org.id':str(c.cfg['org_id']),
        'ttc.consumer.participant.id':c.cfg['participant_id']}
    for offset,context in enumerate(['','control','management','protocol','version']):
        prefix='web.http'+('.'+context if context else '')
        props[prefix+'.port']=str(base+offset);props[prefix+'.path']='/'+(context or 'api')
    properties=c.state/'consumer.properties'
    properties.write_text('\n'.join(k+'='+v for k,v in props.items())+'\n');properties.chmod(0o600)
    log=open(c.state/'edc.log','ab');stop=threading.Event();proc=None;server=None;session=None
    class Proxy(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                if not self.path.startswith('/protocol/') or self.headers.get('Origin'):
                    self.send_error(403);return
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=2*1024*1024:raise ValueError()
                body=self.rfile.read(size)
                route=json.loads((c.state/'route.json').read_text()) if (c.state/'route.json').exists() else {}
                prefix='/providers/'+str(route['provider_machine_id']) if route.get('provider_machine_id') else '/provider'
                code,h,result=raw(c.gateway+prefix+self.path,'POST',body,{'Authorization':'Bearer '+c.token(),'Content-Type':'application/json'})
                self.send_response(code);self.send_header('Content-Type',h.get('Content-Type','application/json'));self.send_header('Content-Length',str(len(result)));self.end_headers();self.wfile.write(result)
            except Exception:self.send_error(502,'Provider unavailable')
        def log_message(self,*args):pass
    def callbacks():
        nonlocal session
        while not stop.is_set():
            try:
                result=c.call('/relay/poll',headers={'X-Relay-Session':session})
                msg=result.get('message')
                if not msg:continue
                if not msg['path'].startswith('/protocol/'):raise RuntimeError('Unexpected callback route')
                code,h,body=raw(f'http://127.0.0.1:{base+3}'+msg['path'],'POST',base64.b64decode(msg['body']),{'Authorization':msg['authorization'],'Content-Type':'application/json'},40)
                c.call('/relay/respond',{'id':msg['id'],'status':code,'body':base64.b64encode(body).decode(),'content_type':h.get('Content-Type','application/json')},{'X-Relay-Session':session})
            except Exception as e:
                if not stop.is_set():
                    if 'HTTP 403' in str(e):
                        try:session=c.call('/relay/claim',{})['session']
                        except Exception:pass
                    print('Callback transport unavailable; retrying.',flush=True);stop.wait(3)
    try:
        session=c.call('/relay/claim',{})['session']
        server=ThreadingHTTPServer(('127.0.0.1',proxy_port),Proxy)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        proc=subprocess.Popen(['java','-Xms64m','-Xmx384m','-Dedc.fs.config='+str(properties),'-jar',str(ROOT/'consumer.jar')],cwd=c.folder,stdout=log,stderr=subprocess.STDOUT)
        for _ in range(90):
            if proc.poll() is not None:raise RuntimeError('EDC failed to start; inspect state/edc.log')
            try:
                if raw(f'http://127.0.0.1:{base}/api/check/health',timeout=2)[0]==200:break
            except OSError:pass
            time.sleep(1)
        else:raise RuntimeError('EDC health check timed out')
        threading.Thread(target=callbacks,daemon=True).start()
        print('Native EDC Consumer ready on this machine. Identity: '+who['participant_id'],flush=True)
        print('Use another terminal: python3 connector.py fetch --contract CONTRACT_ID',flush=True)
        while proc.poll() is None:time.sleep(1)
    except KeyboardInterrupt:pass
    finally:
        stop.set()
        if proc and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        if server:server.shutdown();server.server_close()
        if session:
            try:c.call('/relay/release',{},headers={'X-Relay-Session':session})
            except Exception:pass
        log.close()

def fetch(c,cid):
    dsp=f"http://localhost:{int(c.cfg.get('proxy_port',19194))}/protocol"
    eligibility=c.call('/integration/index.php?action=eligibility&contract_id='+str(cid))
    if not eligibility['active']:raise RuntimeError('Contract is expired or revoked; no negotiation started')
    provider=eligibility.get('provider_participant',c.cfg['provider_id'])
    private_json(c.state/'route.json',{'provider_machine_id':eligibility.get('provider_machine_id',0)})
    catalog=c.management('/v3/catalog/request',{'@context':CTX,'@type':'CatalogRequest','counterPartyId':provider,'counterPartyAddress':dsp,'protocol':'dataspace-protocol-http'})
    datasets=field(catalog,'dataset',[]);datasets=datasets if isinstance(datasets,list) else [datasets]
    asset=f'contract-{cid}-tms'
    dataset=next((d for d in datasets if d.get('@id')==asset),None)
    if dataset is None:raise RuntimeError('Approved product is not in the provider catalog')
    offer=field(dataset,'hasPolicy');offer=offer[0] if isinstance(offer,list) else offer
    offer=copy.deepcopy(offer);offer['@context']=catalog.get('@context',CTX);offer['odrl:assigner']={'@id':provider};offer['odrl:target']={'@id':asset}
    n=c.management('/v3/contractnegotiations',{'@context':CTX,'@type':'ContractRequest','counterPartyAddress':dsp,'protocol':'dataspace-protocol-http','policy':offer})['@id']
    c.wait('/v3/contractnegotiations/'+n+'/state','FINALIZED')
    agreement=c.management('/v3/contractnegotiations/'+n+'/agreement')['@id']
    t=c.management('/v3/transferprocesses',{'@context':CTX,'@type':'TransferRequest','protocol':'dataspace-protocol-http','contractId':agreement,'connectorId':provider,'counterPartyAddress':dsp,'transferType':'HttpData-PULL'})['@id']
    c.wait('/v3/transferprocesses/'+t+'/state','STARTED')
    for _ in range(30):
        try:edr=c.management('/v3/edrs/'+t+'/dataaddress');break
        except RuntimeError:time.sleep(1)
    else:raise RuntimeError('No EDR received')
    transfer={'contract_id':cid,'negotiation':n,'agreement':agreement,'transfer':t,'authorization':field(edr,'authorization'),'metadata':eligibility.get('metadata')}
    private_json(c.state/'last-transfer.json',transfer)
    return pull(c,transfer)

def pull(c,transfer):
    code,h,body=raw(c.gateway+'/data/public',headers={'Authorization':'Bearer '+c.token(),'X-EDC-Authorization':transfer['authorization']})
    if code!=200:raise RuntimeError('Data access rejected (HTTP '+str(code)+')')
    records=json.loads(body)
    if not isinstance(records,list) or not records or not all('TMSEventID' in r for r in records):raise RuntimeError('Unexpected TMS response')
    headers={k.lower():v for k,v in h.items()};exchange=headers['x-exchange-id']
    uuid.UUID(exchange)
    report={'contract_id':transfer['contract_id'],'exchange_id':exchange,'reporter_type':'CONSUMER','edc_transfer_process_id':headers['x-edc-process-id'],'edc_agreement_id':headers['x-edc-agreement-id'],'payload_hash':hashlib.sha256(body).hexdigest(),'bytes_transferred':len(body)}
    folder=c.folder/'received';folder.mkdir(exist_ok=True);folder.chmod(0o700)
    output=folder/(exchange+'.json');output.write_bytes(body);output.chmod(0o600)
    for _ in range(10):
        audit=c.call('/integration/index.php?action=audit',report)
        if audit['verification_status']=='MATCHED':break
        time.sleep(1)
    else:raise RuntimeError('Data saved but audit is not yet MATCHED')
    result={k:v for k,v in transfer.items() if k!='authorization'}
    result.update(status='PASS',machine_id=c.cfg['machine_id'],participant_id=c.cfg['participant_id'],exchange=exchange,bytes=len(body),record_count=len(records),sha256=report['payload_hash'],audit='MATCHED',file=str(output),executed_on=socket.gethostname(),completed_at_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
    private_json(folder/(exchange+'-receipt.json'),result)
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
    return result

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home',type=Path,default=ROOT,help='Installation identity/config/state folder')
    sub=parser.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init');init.add_argument('--name',required=True)
    sub.add_parser('start');sub.add_parser('identity');sub.add_parser('pull')
    f=sub.add_parser('fetch');f.add_argument('--contract',required=True,type=int)
    catalog=sub.add_parser('catalog');catalog.add_argument('--id',type=int)
    request=sub.add_parser('request-contract');request.add_argument('--metadata',required=True,type=int);request.add_argument('--purpose',required=True);request.add_argument('--days',type=int,default=7)
    sub.add_parser('requests')
    args=parser.parse_args();folder=args.home.resolve();folder.mkdir(parents=True,exist_ok=True)
    if args.command=='init':return initialize(folder,args.name)
    c=Client(folder)
    if args.command=='catalog':
        result=c.call('/integration/index.php?action=catalog')
        if args.id is not None:
            result=next((x for x in result['items'] if x['id']==args.id),None)
            if result is None:raise ValueError('Published metadata ID not found')
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    if args.command=='request-contract':
        print(json.dumps(c.call('/integration/index.php?action=contract_request',{'metadata_id':args.metadata,'purpose':args.purpose,'days':args.days}),ensure_ascii=False,indent=2));return
    if args.command=='requests':print(json.dumps(c.call('/integration/index.php?action=contract_requests'),ensure_ascii=False,indent=2));return
    if args.command=='start':return start(c)
    if args.command=='identity':print(json.dumps(c.call('/integration/index.php?action=identity'),indent=2));return
    if args.command=='fetch':return fetch(c,args.contract)
    if args.command=='pull':return pull(c,json.loads((c.state/'last-transfer.json').read_text()))
if __name__=='__main__':
    try:main()
    except Exception as e:print('ERROR: '+str(e),file=sys.stderr);sys.exit(1)
