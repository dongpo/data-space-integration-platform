<?php
// Invoked only by the authenticated administrator workbench via docker exec.
$pdo=new PDO('mysql:host=mysql;dbname=ttcdb;charset=utf8mb4','ttc',getenv('TTC_DB_PASSWORD'),[PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION]);
$pdo->exec("SET time_zone='+00:00'");
$pdo->exec('CREATE TABLE IF NOT EXISTS edc_demo_providers (machine_id BIGINT PRIMARY KEY, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)');
$pdo->exec('CREATE TABLE IF NOT EXISTS edc_demo_contract_routes (contract_id BIGINT PRIMARY KEY, provider_machine_id BIGINT NOT NULL)');
require_once __DIR__.'/metadata.php';
mdinit();
$in=json_decode(stream_get_contents(STDIN),true,32,JSON_THROW_ON_ERROR);
function query($sql,$args=[]) {global $pdo;$s=$pdo->prepare($sql);$s->execute($args);return $s;}
function need($condition,$message) {if(!$condition)throw new RuntimeException($message);}
try {
 $action=$in['action'];
 if($action==='cloud_current') {
  $c=query("SELECT thisid AS contract_id,status FROM gaia_contracts WHERE provider_org_id=1 AND applicant_org_id=2 AND JSON_EXTRACT(application_snapshot,'$.cloud_demo')=true ORDER BY thisid DESC LIMIT 1")->fetch(PDO::FETCH_ASSOC);
  echo json_encode($c?:['contract_id'=>null,'status'=>null]);exit;
 }
 if(in_array($action,['cloud_create','authorize'],true))throw new RuntimeException('Direct authorization disabled; Consumer request, Provider confirmation and intermediary approval required');
 if($action==='cloud_terminate') {
  $id=(int)($in['contract_id']??0);
  need(query("SELECT thisid FROM gaia_contracts WHERE thisid=? AND provider_org_id=1 AND applicant_org_id=2 AND JSON_EXTRACT(application_snapshot,'$.cloud_demo')=true",[$id])->fetch(),'Not a cloud demonstration contract');
  query("UPDATE gaia_contracts SET status=3,terminated_at=NOW(),terminated_reason='Cloud demo terminated by administrator' WHERE thisid=?",[$id]);
  echo json_encode(['contract_id'=>$id,'active'=>false]);exit;
 }

 if($action==='role_machine'){
  $machine=(int)$in['machine_id'];$provider=$in['role']==='provider';mdactive($machine,$provider);
  $payload=$in['payload'];$payload['_actor']=$in['_actor'];echo json_encode(mdmachine($payload['action'],$machine,$provider,$payload));exit;
 }
 if($action==='identity_role') {echo json_encode(mdactive((int)$in['machine_id'],$in['role']==='provider'));exit;}
 if($action==='all_contracts'){
  echo json_encode(['contracts'=>query('SELECT c.thisid AS contract_id,c.status,c.provider_org_id,c.applicant_org_id,c.effective_at,c.expired_at,cm.request_id,r.provider_machine_id FROM gaia_contracts c LEFT JOIN edc_contract_metadata cm ON cm.contract_id=c.thisid LEFT JOIN edc_demo_contract_routes r ON r.contract_id=c.thisid ORDER BY c.thisid DESC')->fetchAll(PDO::FETCH_ASSOC)]);exit;
 }
 if($action==='terminate_contract') {
  $id=(int)$in['contract_id'];$note=mdtext($in['note']??null,'termination reason',2000);
  $pdo->beginTransaction();$c=query('SELECT * FROM gaia_contracts WHERE thisid=? FOR UPDATE',[$id])->fetch(PDO::FETCH_ASSOC);need($c,'Unknown contract');need((int)$c['status']===1,'Contract is not active');
  query('UPDATE gaia_contracts SET status=3,terminated_at=NOW(),terminated_reason=? WHERE thisid=?',[$note,$id]);
  $rid=query('SELECT request_id FROM edc_contract_metadata WHERE contract_id=?',[$id])->fetchColumn();
  query('INSERT INTO edc_contract_reviews(request_id,actor,role,decision,note) VALUES(?,?,?,?,?)',[$rid?:0,$in['_actor'],'intermediary','terminated','Contract #'.$id.': '.$note]);
  $pdo->commit();echo json_encode(['contract_id'=>$id,'active'=>false]);exit;
 }
 if(in_array($action,['metadata_queue','request_queue','catalog_list','review_metadata','review_request'],true)){echo json_encode(mdadmin($in));exit;}
 if($action==='list_providers') {
  echo json_encode(['providers'=>query('SELECT m.thisid AS machine_id,m.thisname AS name,m.owner_id AS org_id,m.isopen AS enabled FROM machine_accounts m JOIN edc_demo_providers p ON p.machine_id=m.thisid ORDER BY m.thisid')->fetchAll(PDO::FETCH_ASSOC)]);exit;
 }
 if($action==='enroll_provider') {
  $name=trim($in['name']??'');$pem=trim($in['public_key']??'');
  need(strlen($name)>0 && strlen($name)<=45,'Provider name required (max 45 bytes)');
  need(strlen($pem)<8192 && str_starts_with($pem,'-----BEGIN PUBLIC KEY-----'),'Only public key accepted');
  $detail=openssl_pkey_get_details(openssl_pkey_get_public($pem));
  need($detail && $detail['type']===OPENSSL_KEYTYPE_RSA && $detail['bits']>=2048,'RSA key required');
  $pdo->beginTransaction();
  query('INSERT INTO machine_accounts(thisname,owner_id,machine_url,thispk,isopen) VALUES(?,1,?,?,1)',[$name,'https://consumer.104.199.194.198.sslip.io',$detail['key']]);
  $machine=(int)$pdo->lastInsertId();query('INSERT INTO edc_demo_providers(machine_id) VALUES(?)',[$machine]);$pdo->commit();
  echo json_encode(['machine_id'=>$machine,'org_id'=>1,'participant_id'=>'urn:connector:provider:'.$machine,'role'=>'provider']);exit;
 }
 if($action==='list') {
  $machines=query('SELECT m.thisid AS machine_id,m.thisname AS name,m.owner_id AS org_id,m.isopen AS enabled,e.thisname AS organization FROM machine_accounts m JOIN res_entities e ON e.thisid=m.owner_id WHERE m.thisid>22 AND NOT EXISTS (SELECT 1 FROM edc_demo_providers p WHERE p.machine_id=m.thisid) ORDER BY m.thisid')->fetchAll(PDO::FETCH_ASSOC);
  foreach($machines as &$m) $m['contracts']=query('SELECT c.thisid AS contract_id,c.status,c.effective_at,c.expired_at,c.product_id,c.version_id,r.provider_machine_id FROM gaia_contracts c LEFT JOIN edc_demo_contract_routes r ON r.contract_id=c.thisid WHERE c.applicant_org_id=? ORDER BY c.thisid DESC',[$m['org_id']])->fetchAll(PDO::FETCH_ASSOC);
  echo json_encode(['consumers'=>$machines]);exit;
 }
 if($action==='enroll') {
  $name=trim($in['name']??'');$pem=trim($in['public_key']??'');
  need(strlen($name)>0 && strlen($name)<=45,'Consumer name required (max 45 bytes)');
  need(strlen($pem)<8192 && str_starts_with($pem,'-----BEGIN PUBLIC KEY-----'),'Only a public key is accepted');
  $key=openssl_pkey_get_public($pem);$detail=$key?openssl_pkey_get_details($key):false;
  need($detail && $detail['type']===OPENSSL_KEYTYPE_RSA && $detail['bits']>=2048,'RSA public key must be at least 2048 bits');
  $pdo->beginTransaction();
  query('INSERT INTO res_entities(thisname,thiscode,isopen) VALUES (?,?,1)',[$name,'CONSUMER-'.bin2hex(random_bytes(12))]);$org=(int)$pdo->lastInsertId();
  query('INSERT INTO machine_accounts(thisname,owner_id,machine_url,thispk,isopen) VALUES (?,?,?,?,1)',[$name,$org,'https://consumer.104.199.194.198.sslip.io',$detail['key']]);$machine=(int)$pdo->lastInsertId();
  $pdo->commit();echo json_encode(['machine_id'=>$machine,'org_id'=>$org,'participant_id'=>'urn:connector:consumer:'.$machine]);exit;
 }
 $machine=(int)($in['machine_id']??0);
 $m=query('SELECT * FROM machine_accounts WHERE thisid=? AND thisid>22',[$machine])->fetch(PDO::FETCH_ASSOC);
 need($m,'Unknown enrolled consumer');
 if($action==='disable' || $action==='enable') {
  query('UPDATE machine_accounts SET isopen=? WHERE thisid=?',[$action==='enable'?1:0,$machine]);
  echo json_encode(['machine_id'=>$machine,'enabled'=>$action==='enable']);exit;
 }
 if($action==='authorize') {
  need((int)$m['isopen']===1,'Consumer identity is disabled');
  $days=(int)($in['days']??7);need($days>=1 && $days<=30,'Validity must be 1 to 30 days');
  $provider=(int)($in['provider_machine_id']??0);
  need(!$provider,'Independent Provider contracts require a reviewed catalog request');
  if($provider) need(query('SELECT p.machine_id FROM edc_demo_providers p JOIN machine_accounts m ON m.thisid=p.machine_id WHERE p.machine_id=? AND m.isopen=1',[$provider])->fetch(),'Provider not registered or disabled');
  $pdo->beginTransaction();
  query("INSERT INTO gaia_subscriptions(product_id,version_id,applicant_org_id,provider_org_id,applied_actions,applied_constraints,status,approved_at) VALUES(101,201,?,1,'[\"query\"]','{}',1,NOW())",[$m['owner_id']]);$application=(int)$pdo->lastInsertId();
  $policy=json_encode(['@type'=>'Agreement','assigner'=>$provider?'urn:connector:provider:'.$provider:'urn:connector:provider','assignee'=>'urn:connector:consumer:'.$machine,'permission'=>[['action'=>'use']]]);
  query("INSERT INTO gaia_contracts(application_id,product_id,version_id,provider_org_id,applicant_org_id,contract_duration_days,effective_at,expired_at,allowed_actions,constraints,prohibited_actions,version_snapshot,application_snapshot,odrl_agreement_json,status) VALUES(?,101,201,1,?,?,DATE_SUB(NOW(),INTERVAL 1 MINUTE),DATE_ADD(NOW(),INTERVAL ? DAY),'[\"query\"]','{}','[]','{}','{}',?,1)",[$application,$m['owner_id'],$days,$days,$policy]);
  $id=(int)$pdo->lastInsertId();if($provider)query('INSERT INTO edc_demo_contract_routes(contract_id,provider_machine_id) VALUES(?,?)',[$id,$provider]);$pdo->commit();echo json_encode(['machine_id'=>$machine,'org_id'=>(int)$m['owner_id'],'contract_id'=>$id,'provider_machine_id'=>$provider,'product_id'=>101,'version_id'=>201]);exit;
 }
 if($action==='revoke') {
  $id=(int)($in['contract_id']??0);
  $s=query("UPDATE gaia_contracts SET status=3,terminated_at=NOW(),terminated_reason='Revoked by authenticated demo administrator' WHERE thisid=? AND applicant_org_id=? AND thisid<>401",[$id,$m['owner_id']]);
  need($s->rowCount()===1,'Contract not found or not owned by this consumer');
  echo json_encode(['contract_id'=>$id,'active'=>false]);exit;
 }
 throw new RuntimeException('Unsupported administrator operation');
} catch(Throwable $e) {
 if($pdo->inTransaction())$pdo->rollBack();fwrite(STDERR,$e->getMessage());exit(1);
}
