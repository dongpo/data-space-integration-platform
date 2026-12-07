"""Repackage audited source and hash-pinned runtime; never copy local identities."""
from pathlib import Path
import sys,json,hashlib,tarfile,zipfile
ROOT=Path(__file__).resolve().parents[1]
def digest(b):return hashlib.sha256(b).hexdigest()
def main(bundle):
 version=json.loads((ROOT/'provenance/SOURCE_VERSION.json').read_text())
 assert digest(bundle.read_bytes())==version['runtime_bundle_sha256'],'Runtime bundle checksum mismatch'
 checks=json.loads((ROOT/'provenance/runtime-sha256.json').read_text());runtime={}
 with tarfile.open(bundle) as t:
  for m in t:
   if not m.isfile():continue
   assert m.name in checks,'Unexpected runtime entry'
   b=t.extractfile(m).read();assert digest(b)==checks[m.name];runtime[m.name]=b
 assert set(runtime)==set(checks),'Missing runtime entries'
 out=ROOT/'dist';out.mkdir(exist_ok=True)
 for role in ['provider','consumer']:
  folder=ROOT/'connectors'/role
  files={str(p.relative_to(folder)):p.read_bytes() for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='manifest.json'}
  files.update({n.split('/',1)[1]:b for n,b in runtime.items() if n.startswith(role+'/')})
  assert not any(n in files for n in ['config.json','enrollment.json','source.json','metadata.json','tms-cookie.txt'])
  files['manifest.json']=json.dumps({'version':'integration-v2026.12.07','files':{n:digest(b) for n,b in files.items()}},ensure_ascii=False,indent=2).encode()
  with zipfile.ZipFile(out/(role+'-connector.zip'),'w',compression=zipfile.ZIP_DEFLATED) as z:
   for n,b in sorted(files.items()):
    info=zipfile.ZipInfo(role+'-connector/'+n,date_time=(2026,12,7,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.create_system=3;info.external_attr=((0o100755 if n.endswith('.command') else 0o100644)<<16);z.writestr(info,b)
 (out/'SHA256SUMS.txt').write_text(''.join(digest(p.read_bytes())+'  '+p.name+'\n' for p in sorted(out.glob('*-connector.zip'))))
 print('Verified runtime; built Provider and Consumer packages in',out)
if __name__=='__main__':
 if len(sys.argv)!=2:raise SystemExit('Usage: python3 tools/package_connectors.py /path/to/runtime-bundle.tar.gz')
 main(Path(sys.argv[1]))
