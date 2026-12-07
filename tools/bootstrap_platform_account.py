"""Initialize the first intermediary account on a NEW deployment only."""
from pathlib import Path
import os,sys,json,getpass
os.umask(0o077)
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'demo'))
import role_auth
if __name__=='__main__':
 if len(sys.argv)!=3:raise SystemExit('Usage: bootstrap_platform_account.py /private/path/users.json username')
 target=Path(sys.argv[1]);target.parent.mkdir(parents=True,exist_ok=True)
 password=getpass.getpass('New intermediary password: ')
 if len(password)<16:raise SystemExit('Use at least 16 characters')
 if password!=getpass.getpass('Confirm password: '):raise SystemExit('Passwords differ')
 with target.open('x') as f:json.dump({sys.argv[2]:role_auth.entry(password,'intermediary',None)},f)
 print('Created intermediary credential file; existing account files are never overwritten.')
