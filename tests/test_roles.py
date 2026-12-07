import sys,types,importlib.util,tempfile,json,unittest,threading,urllib.request,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'demo'))
import role_auth
class AuthTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();role_auth.PATH=Path(self.tmp.name)/'users.json';role_auth.PATH.write_text(json.dumps({r:role_auth.entry('test-only-password',r,m) for r,m in [('consumer',22),('provider',11),('intermediary',None)]}));role_auth.SESSIONS.clear();role_auth.ATTEMPTS.clear()
 def tearDown(self):self.tmp.cleanup()
 def test_login_roles_logout_disabled(self):
  for role in ['consumer','provider','intermediary']:
   token,u=role_auth.login(role,'test-only-password','test');self.assertEqual(u['role'],role)
   cookie='workbench_session='+token;self.assertEqual(role_auth.current(cookie)['role'],role);role_auth.logout(cookie);self.assertIsNone(role_auth.current(cookie))
  with self.assertRaises(PermissionError):role_auth.login('provider','wrong','test')
  token,_=role_auth.login('provider','test-only-password','test');users=role_auth.users();users['provider']['enabled']=False;role_auth.PATH.write_text(json.dumps(users));self.assertIsNone(role_auth.current('workbench_session='+token))
 def test_rate_limit_and_binding(self):
  for _ in range(8):
   with self.assertRaises(PermissionError):role_auth.login('consumer','wrong','test')
  with self.assertRaises(PermissionError):role_auth.login('consumer','test-only-password','test')
  new=role_auth.create('local-provider','provider',100047);t,u=role_auth.login(new['username'],new['password'],'other');self.assertEqual(u['machine_id'],100047)
class PermissionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  for name in ['live_walkthrough','consumer_admin','ttc_test_client']:
   sys.modules[name]=types.ModuleType(name)
  sys.modules['ttc_test_client'].call=lambda *a:{};sys.modules['ttc_test_client'].token=lambda *a:'';sys.modules['ttc_test_client'].BASE='http://test'
  spec=importlib.util.spec_from_file_location('test_workbench',ROOT/'demo/workbench.py');cls.w=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.w)
  cls.h=object.__new__(cls.w.Handler)
 def test_permissions(self):
  for role,mid in [('consumer',22),('provider',11),('intermediary',None),('consumer',100051),('provider',100050)]:
   u=dict(username=role,role=role,machine_id=mid)
   for p in ['/api/reset','/api/terminate','/recording']:
    self.assertFalse(self.h.allowed(u,'POST',p))
   self.assertEqual(self.h.allowed(u,'POST','/api/access'),role=='consumer' and mid==22)
   self.assertEqual(self.h.allowed(u,'POST','/api/consumers'),role=='intermediary')
   self.assertEqual(self.h.allowed(u,'GET','/api/consumers'),role=='intermediary')
 def test_server_owned_actor_and_machine(self):
  seen=[];self.w.consumer_admin.database=lambda p:seen.append(p) or {}
  u=dict(username='actual-provider',role='provider',machine_id=100050)
  self.h.workflow(u,{'action':'provider_decision','machine_id':11,'_actor':'forged','request_id':8})
  self.assertEqual(seen[0]['machine_id'],100050);self.assertEqual(seen[0]['_actor'],'actual-provider')
  for action in ['review_request','terminate_contract','cloud_create','authorize']:
   with self.assertRaises(PermissionError):self.h.workflow(u,{'action':action})
if __name__=='__main__':unittest.main()
