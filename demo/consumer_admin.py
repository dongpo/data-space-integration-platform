"""Workbench administration for explicitly approved, separately keyed consumers."""
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from test_edc_exchange import request, CTX, NS, PROVIDER

GATEWAY='https://consumer.104.199.194.198.sslip.io'
def database(payload):
    proc=subprocess.run(['docker','exec','-i','ttc-demo-php','php','/tmp/consumer-admin.php'],input=json.dumps(payload).encode(),capture_output=True,timeout=20)
    if proc.returncode:raise ValueError(proc.stderr.decode()[:300])
    return json.loads(proc.stdout)

def publish(c):
    cid=c['contract_id'];asset=f'contract-{cid}-tms';policy=f'contract-{cid}-policy'
    # The deployed product is the TMS query API; no arbitrary source URL is accepted.
    request(PROVIDER,'/v3/assets',{'@context':CTX,'@id':asset,'properties':{'name':'TMS traffic incidents','ttcContractId':str(cid)},'dataAddress':{'type':'HttpData','baseUrl':'http://www.1968.com.tw/TMSEventService/TrafficIncident.ashx?type=json','authKey':'Cookie','secretName':'tms-upstream-cookie','method':'GET',**{'https://geomni.tw/ttc/'+k:str(v) for k,v in {'contractId':cid,'productId':101,'versionId':201,'providerOrg':1,'consumerOrg':c['org_id']}.items()}}})
    for name,permission in [(policy+'-access',[]),(policy,[{'action':'use','constraint':[{'leftOperand':'https://geomni.tw/ttc/approvedContract','operator':'eq','rightOperand':f'{cid}:101:201'}]}])]:
        request(PROVIDER,'/v3/policydefinitions',{'@context':CTX,'@id':name,'@type':'PolicyDefinition','policy':{'@context':'http://www.w3.org/ns/odrl.jsonld','@type':'Set','permission':permission}})
    request(PROVIDER,'/v3/contractdefinitions',{'@context':CTX,'@id':f'contract-{cid}-definition','@type':'ContractDefinition','accessPolicyId':policy+'-access','contractPolicyId':policy,'assetsSelector':[{'operandLeft':NS+'id','operator':'=','operandRight':asset}]})

def action(payload):
    result=database(payload)
    if payload['action'] in ('enroll','enroll_provider'):
        result.update(gateway=GATEWAY,client_id=f"did:web:consumer.104.199.194.198.sslip.io:connector:{result['machine_id']}",provider_id='urn:connector:provider',edc_version='0.14.1')
    if payload['action']=='enroll_provider':result.update(provider_id=result['participant_id'])
    if payload['action']=='review_request' and result.get('contract_id') and result.get('provider_machine_id')==11 and result.get('machine_id')!=22:
        try:publish(result)
        except Exception:
            database({'action':'revoke','machine_id':result['machine_id'],'contract_id':result['contract_id']})
            raise RuntimeError('Catalog publication failed; the new contract was revoked. Retry authorization.')
    return result

def restore_catalog():
    for m in database({'action':'list'})['consumers']:
        if not int(m['enabled']):continue
        for c in m['contracts']:
            if int(c['status'])==1 and not c.get('provider_machine_id'):
                asset=f"contract-{c['contract_id']}-tms"
                try:request(PROVIDER,'/v3/assets/'+asset)
                except RuntimeError:publish(dict(c,org_id=m['org_id']))
