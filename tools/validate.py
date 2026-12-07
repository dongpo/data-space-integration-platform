"""Offline source syntax and release hygiene validation. Does not touch services."""
from pathlib import Path
import ast,json,re,subprocess,xml.etree.ElementTree as ET
R=Path(__file__).resolve().parents[1];count=0
for p in R.rglob('*'):
 if not p.is_file() or any(x in p.relative_to(R).parts for x in ['.git','dist','__pycache__','runtime']):continue
 if p.suffix=='.py':ast.parse(p.read_text(),filename=str(p));count+=1
 if p.suffix=='.json':json.loads(p.read_text())
 if p.suffix in ['.sh','.command']:subprocess.run(['bash','-n',str(p)],check=True)
 if p.name=='pom.xml':ET.fromstring(p.read_text())
 if p.suffix in ['.pem','.key','.sqlite','.jar'] or p.name in ['workbench-users.json','tms-cookie.txt','enrollment.json']:raise AssertionError('Forbidden runtime material: '+str(p))
 try:t=p.read_text()
 except UnicodeError:continue
 if re.search(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',t):raise AssertionError('Private key material: '+str(p))
print('PASS:',count,'Python files; JSON, XML, shell syntax and forbidden runtime files checked')
