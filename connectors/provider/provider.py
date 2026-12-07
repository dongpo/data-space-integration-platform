#!/usr/bin/env python3
"""Fixed TMS-schema Provider: native EDC control/data planes, outbound HTTPS relay."""
import urllib.parse
import argparse,base64,hashlib,json,os,re,secrets,socket,subprocess,sys,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from connector_common import Client,initialize,raw,private_json,CTX,NS
from source_http import configuration,http_settings,fetch_http
ROOT=Path(__file__).resolve().parent
MAX_DATA=16*1024*1024

def source_payload(home):
    spec=configuration(home)
    if spec.get('mode')=='file':
        path=(home/spec['path']).resolve()
        if path.stat().st_size>MAX_DATA:raise ValueError('Source exceeds 16 MiB demo limit')
        body=path.read_bytes();kind='local TMS JSON snapshot'
    elif spec.get('mode')=='tms_http':
        body=fetch_http(home,spec)
        kind='live TMS HTTP source'
    else:raise ValueError('source.json mode must be file or tms_http')
    if len(body)>MAX_DATA:raise ValueError('Source exceeds 16 MiB demo limit')
    try:rows=json.loads(body)
    except (ValueError,UnicodeError):raise ValueError('TMS source did not return valid JSON; check endpoint and authentication') from None
    if not isinstance(rows,list) or not rows or not all(isinstance(x,dict) and 'TMSEventID' in x for x in rows):raise ValueError('Expected nonempty TMS event array with TMSEventID')
    return body,kind,len(rows)

def validate_source(body,metadata):
    rows=json.loads(body)
    checks={'string':lambda x:isinstance(x,str),'number':lambda x:isinstance(x,(int,float)) and not isinstance(x,bool),'integer':lambda x:isinstance(x,int) and not isinstance(x,bool),'boolean':lambda x:isinstance(x,bool),'array':lambda x:isinstance(x,list),'object':lambda x:isinstance(x,dict)}
    for row in rows:
        for field in metadata.get('schema',{}).get('fields',[]):
            if field['name'] not in row:
                if field['required']:raise ValueError('Source missing reviewed field '+field['name'])
            elif not checks[field['type']](row[field['name']]):raise ValueError('Source type differs from reviewed metadata: '+field['name'])

def publish(c,contract,source_port):
    cid=int(contract['contract_id']);asset=f'contract-{cid}-tms';policy=asset+'-policy'
    metadata=json.loads(contract['metadata_snapshot']) if contract.get('metadata_snapshot') else {}
    c.management('/v3/assets',{'@context':CTX,'@id':asset,'properties':{'name':metadata.get('title','TMS via local Provider'),'ttcContractId':cid,'providerMachineId':c.cfg['machine_id'],'description':metadata.get('description',''),'metadataId':str(contract.get('metadata_id') or ''),'metadataHash':contract.get('metadata_hash') or '','metadataSnapshot':json.dumps(metadata,ensure_ascii=False)},'dataAddress':{'type':'HttpData','baseUrl':f'http://127.0.0.1:{source_port}/tms?contract={cid}','method':'GET','authKey':'X-Source-Key','secretName':'tms-upstream-cookie',**{'https://geomni.tw/ttc/'+k:str(v) for k,v in {'contractId':cid,'productId':contract['product_id'],'versionId':contract['version_id'],'providerOrg':contract['provider_org_id'],'consumerOrg':contract['applicant_org_id']}.items()}}})
    for suffix,permission in [('-access',[]),('',[{'action':'use','constraint':[{'leftOperand':'https://geomni.tw/ttc/approvedContract','operator':'eq','rightOperand':f"{cid}:{contract['product_id']}:{contract['version_id']}"}]}])]:
        c.management('/v3/policydefinitions',{'@context':CTX,'@id':policy+suffix,'@type':'PolicyDefinition','policy':{'@context':'http://www.w3.org/ns/odrl.jsonld','@type':'Set','permission':permission}})
    c.management('/v3/contractdefinitions',{'@context':CTX,'@id':asset+'-definition','@type':'ContractDefinition','accessPolicyId':policy+'-access','contractPolicyId':policy,'assetsSelector':[{'operandLeft':NS+'id','operator':'=','operandRight':asset}]})

def start(c):
    if c.call('/integration/index.php?action=identity').get('role')!='provider':raise RuntimeError('Approved Provider identity required')
    source_payload(c.folder)
    base=int(c.cfg.get('base_port',45191));dp=int(c.cfg.get('data_port',45181));proxy=int(c.cfg.get('proxy_port',45196));source_port=int(c.cfg.get('source_port',45197))
    c.cfg['base_port']=base
    for port in [*range(base,base+5),dp,dp+1,dp+4,proxy,source_port]:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(('127.0.0.1',port))
    keyfile=c.state/'management-key'
    if not keyfile.exists():keyfile.write_text(secrets.token_urlsafe(32));keyfile.chmod(0o600)
    source_key=c.state/'source-key';source_key.write_text(secrets.token_urlsafe(32));source_key.chmod(0o600)
    signing=c.state/'edr-private.pem';public=c.state/'edr-public.pem'
    if not signing.exists():
        subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',str(signing)],check=True,capture_output=True)
        signing.chmod(0o600)
    public.write_bytes(subprocess.check_output(['openssl','pkey','-in',str(signing),'-pubout']));public.chmod(0o600)
    shared={'edc.participant.id':c.cfg['participant_id'],'edc.hostname':'localhost','ttc.base.url':c.gateway,'ttc.client.id':c.cfg['client_id'],'ttc.private.key.path':str(c.key),'ttc.provider.participant.id':c.cfg['participant_id'],'ttc.provider.org.id':str(c.cfg['org_id']),'ttc.consumer.org.id':'0','ttc.consumer.participant.id':'unused'}
    cp=dict(shared,**{'edc.dsp.callback.address':'http://localhost:19194/protocol','web.http.management.auth.type':'tokenbased','web.http.management.auth.key':keyfile.read_text()})
    for offset,context in enumerate(['','control','management','protocol','version']):
        prefix='web.http'+('.'+context if context else '');cp[prefix+'.port']=str(base+offset);cp[prefix+'.path']='/'+(context or 'api')
    data=dict(shared,**{'edc.component.id':'local-provider-'+str(c.cfg['machine_id']),'web.http.port':str(dp),'web.http.path':'/api','web.http.control.port':str(dp+1),'web.http.control.path':'/control','web.http.public.port':str(dp+4),'web.http.public.path':'/public','edc.dataplane.api.public.baseurl':c.gateway+'/data/public','edc.dpf.selector.url':f'http://127.0.0.1:{base+1}/control/v1/dataplanes','edc.transfer.proxy.token.signer.privatekey.alias':'private-key','edc.transfer.proxy.token.verifier.publickey.alias':'public-key','tms.secret.private-key.path':str(signing),'tms.secret.public-key.path':str(public),'tms.secret.tms-upstream-cookie.path':str(source_key)})
    stop=threading.Event();children=[];servers=[];logs=[];session=None;published=set();descriptions={}
    def answer(handler,status,body,headers):
        handler.send_response(status)
        for k,v in headers.items():
            if k.lower() in ('content-type','x-exchange-id','x-edc-process-id','x-edc-agreement-id'):handler.send_header(k,v)
        handler.send_header('Content-Length',str(len(body)));handler.end_headers();handler.wfile.write(body)
    class Source(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed=urllib.parse.urlsplit(self.path)
            if parsed.path!='/tms' or not secrets.compare_digest(self.headers.get('X-Source-Key',''),source_key.read_text()):self.send_error(403);return
            try:
                body,kind,count=source_payload(c.folder)
                cid=int(urllib.parse.parse_qs(parsed.query).get('contract',['0'])[0])
                if cid not in descriptions:raise ValueError('Contract source not published')
                metadata=descriptions[cid]
                if metadata:
                    mode=json.loads((c.folder/'source.json').read_text())['mode']
                    if (metadata['data_mode']=='live')!=(mode=='tms_http'):raise ValueError('Source mode differs from reviewed metadata')
                    validate_source(body,metadata)
                private_json(c.state/'source-last-read.json',{'source':kind,'executed_on':socket.gethostname(),'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body),'record_count':count,'at':time.time()})
                answer(self,200,body,{'Content-Type':'application/json'})
            except Exception as e:
                private_json(c.state/'source-last-error.json',{'error':str(e) if isinstance(e,(ValueError,RuntimeError)) else 'Source read failed','at':time.time()})
                self.send_error(502,'Local TMS source unavailable')
        def log_message(self,*args):pass
    class Callback(BaseHTTPRequestHandler):
        def do_POST(self):
            if not re.fullmatch(r'/callback/\d+/protocol/[^?]+',self.path) or self.headers.get('Origin'):self.send_error(403);return
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<2*1024*1024:self.send_error(400);return
            try:
                code,h,b=raw(c.gateway+'/provider-callback/'+self.path[len('/callback/'):],'POST',self.rfile.read(size),{'Authorization':'Bearer '+c.token(),'Content-Type':'application/json'})
                answer(self,code,b,h)
            except Exception:self.send_error(502)
        def log_message(self,*args):pass
    def rewrite_callbacks(obj):
        if isinstance(obj,dict):
            for key,value in obj.items():
                if key.split('/')[-1].split(':')[-1]=='callbackAddress':
                    match=re.fullmatch(r'http://127.0.0.1:8083/callback/(\d+)/protocol',str(value))
                    if not match:raise ValueError('Unexpected Consumer callback')
                    obj[key]=f'http://127.0.0.1:{proxy}/callback/{match[1]}/protocol'
                else:rewrite_callbacks(value)
        elif isinstance(obj,list):
            for value in obj:rewrite_callbacks(value)
    def handle(msg):
        try:
            if msg['path']=='/public' and msg.get('method')=='GET':
                code,h,b=raw(f'http://127.0.0.1:{dp+4}/public',headers={'Authorization':msg['authorization']},timeout=45)
            elif msg['path'].startswith('/protocol/') and msg.get('method')=='POST':
                body=json.loads(base64.b64decode(msg['body']));rewrite_callbacks(body)
                code,h,b=raw(f'http://127.0.0.1:{base+3}'+msg['path'],'POST',json.dumps(body).encode(),{'Authorization':msg['authorization'],'Content-Type':'application/json'},45)
            else:code,h,b=403,{},b''
            if len(b)>MAX_DATA:code,h,b=413,{},b''
            safe={k:v for k,v in h.items() if k.lower() in ('content-type','x-exchange-id','x-edc-process-id','x-edc-agreement-id')}
            c.call('/relay/respond',{'id':msg['id'],'status':code,'body':base64.b64encode(b).decode(),'headers':safe},{'X-Relay-Session':session})
        except Exception as e:print('Provider relay request failed:',str(e),flush=True)
    def relay():
        nonlocal session
        while not stop.is_set():
            try:
                msg=c.call('/relay/poll',headers={'X-Relay-Session':session}).get('message')
                if msg:threading.Thread(target=handle,args=(msg,),daemon=True).start()
            except Exception as e:
                if not stop.is_set():
                    if 'HTTP 403' in str(e):
                        try:session=c.call('/relay/claim',{})['session']
                        except Exception:pass
                    print('Provider relay unavailable; retrying.',flush=True);stop.wait(3)
    def catalog():
        while not stop.is_set():
            try:
                for contract in c.call('/integration/index.php?action=provider_contracts')['contracts']:
                    cid=int(contract['contract_id'])
                    if cid not in published:
                        publish(c,contract,source_port)
                        descriptions[cid]=json.loads(contract['metadata_snapshot']) if contract.get('metadata_snapshot') else {}
                        published.add(cid);print('Published approved TMS contract',cid,flush=True)
            except Exception as e:print('Catalog synchronization failed:',str(e),flush=True)
            stop.wait(3)
    try:
        session=c.call('/relay/claim',{})['session']
        for port,handler in [(source_port,Source),(proxy,Callback)]:
            server=ThreadingHTTPServer(('127.0.0.1',port),handler);servers.append(server);threading.Thread(target=server.serve_forever,daemon=True).start()
        for name,props,jar,port in [('control',cp,'provider-control.jar',base),('data',data,'provider-data.jar',dp)]:
            path=c.state/(name+'.properties');path.write_text('\n'.join(k+'='+v for k,v in props.items())+'\n');path.chmod(0o600)
            log=open(c.state/(name+'.log'),'ab');logs.append(log)
            child=subprocess.Popen(['java','-Xms64m','-Xmx384m','-Dedc.fs.config='+str(path),'-jar',str(ROOT/jar)],cwd=c.folder,stdout=log,stderr=subprocess.STDOUT);children.append(child)
            for _ in range(90):
                if child.poll() is not None:raise RuntimeError(name+' plane failed; inspect state/'+name+'.log')
                try:
                    if raw(f'http://127.0.0.1:{port}/api/check/health',timeout=2)[0]==200:break
                except OSError:pass
                time.sleep(1)
            else:raise RuntimeError(name+' plane health check timed out')
        threading.Thread(target=relay,daemon=True).start();threading.Thread(target=catalog,daemon=True).start()
        print('Native EDC Provider ready. Source remains on this local machine. HTTPS cloud relay enabled.',flush=True)
        while all(p.poll() is None for p in children):time.sleep(1)
        raise RuntimeError('A Provider runtime stopped; inspect state logs')
    except KeyboardInterrupt:pass
    finally:
        stop.set()
        for p in children:
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        for server in servers:server.shutdown();server.server_close()
        for log in logs:log.close()
        if session:
            try:c.call('/relay/release',{},headers={'X-Relay-Session':session})
            except Exception:pass

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser();parser.add_argument('--home',type=Path,default=ROOT);sub=parser.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init');init.add_argument('--name',required=True)
    for name in ['identity','check-source','start']:sub.add_parser(name)
    test=sub.add_parser('test-source');test.add_argument('--metadata',type=Path)
    submit=sub.add_parser('submit-metadata');submit.add_argument('--file',type=Path,default=Path('metadata.json'))
    sub.add_parser('submissions')
    args=parser.parse_args();home=args.home.resolve();home.mkdir(parents=True,exist_ok=True)
    if args.command=='init':
        initialize(home,args.name)
        p=home/'enrollment.json';data=json.loads(p.read_text());data['role']='provider';private_json(p,data);return
    if args.command in ('check-source','test-source'):
        started=time.monotonic();body,kind,count=source_payload(home);spec=configuration(home)
        report={'status':'PASS','source':kind,'records':count,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest(),'elapsed_seconds':round(time.monotonic()-started,3)}
        if spec['mode']=='tms_http':report.update(http_settings(home,spec)[3],http_status=200)
        metadata_path=getattr(args,'metadata',None)
        if metadata_path:
            metadata=json.loads((home/metadata_path).read_text());validate_source(body,metadata)
            if (metadata['data_mode']=='live')!=(spec['mode']=='tms_http'):raise ValueError('Source mode differs from metadata')
            report['metadata_check']='PASS'
        print(json.dumps(report,ensure_ascii=False,indent=2));return
    c=Client(home)
    if args.command=='submit-metadata':
        path=args.file if args.file.is_absolute() else home/args.file
        if path.stat().st_size>32768:raise ValueError('Metadata file exceeds 32 KiB')
        print(json.dumps(c.call('/integration/index.php?action=metadata_submit',{'metadata':json.loads(path.read_text())}),ensure_ascii=False,indent=2));return
    if args.command=='submissions':print(json.dumps(c.call('/integration/index.php?action=metadata_submissions'),ensure_ascii=False,indent=2));return
    if args.command=='identity':print(json.dumps(c.call('/integration/index.php?action=identity'),indent=2));return
    start(c)
if __name__=='__main__':
    try:main()
    except Exception as e:print('ERROR:',str(e),file=sys.stderr);sys.exit(1)
