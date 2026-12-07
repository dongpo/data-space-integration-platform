<?php
// Shared transactional metadata/catalog workflow. No data-source URL or credentials stored here.
function mdq($sql,$args=[]) {global $pdo;$s=$pdo->prepare($sql);$s->execute($args);return $s;}
function mdneed($ok,$message){if(!$ok)throw new InvalidArgumentException($message);}
function mdinit(){global $pdo;
 $pdo->exec("CREATE TABLE IF NOT EXISTS edc_contract_reviews (id BIGINT AUTO_INCREMENT PRIMARY KEY,request_id BIGINT NOT NULL,actor VARCHAR(120) NOT NULL,role VARCHAR(20) NOT NULL,decision VARCHAR(20) NOT NULL,note TEXT NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB");

 $pdo->exec("CREATE TABLE IF NOT EXISTS edc_metadata (id BIGINT AUTO_INCREMENT PRIMARY KEY,provider_machine_id BIGINT NOT NULL,metadata_json MEDIUMTEXT NOT NULL,metadata_hash CHAR(64) NOT NULL,status VARCHAR(16) NOT NULL DEFAULT 'pending',review_note TEXT,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,reviewed_at DATETIME NULL,UNIQUE KEY provider_content(provider_machine_id,metadata_hash)) ENGINE=InnoDB");
 $pdo->exec("CREATE TABLE IF NOT EXISTS edc_metadata_reviews (id BIGINT AUTO_INCREMENT PRIMARY KEY,metadata_id BIGINT NOT NULL,decision VARCHAR(16) NOT NULL,note TEXT NOT NULL,reviewer VARCHAR(80) NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB");
 $pdo->exec("CREATE TABLE IF NOT EXISTS edc_catalog_requests (id BIGINT AUTO_INCREMENT PRIMARY KEY,metadata_id BIGINT NOT NULL,consumer_machine_id BIGINT NOT NULL,purpose TEXT NOT NULL,days INT NOT NULL,status VARCHAR(16) NOT NULL DEFAULT 'pending',review_note TEXT,contract_id BIGINT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,reviewed_at DATETIME NULL,KEY consumer_metadata(consumer_machine_id,metadata_id)) ENGINE=InnoDB");
 $pdo->exec("CREATE TABLE IF NOT EXISTS edc_contract_metadata (contract_id BIGINT PRIMARY KEY,metadata_id BIGINT NOT NULL,metadata_hash CHAR(64) NOT NULL,metadata_snapshot MEDIUMTEXT NOT NULL,request_id BIGINT NOT NULL UNIQUE) ENGINE=InnoDB");
}
function mdtext($v,$name,$max){mdneed(is_string($v)&&strlen(trim($v))>0&&strlen($v)<=$max,"Invalid $name");mdneed(!preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f]/',$v),"Invalid control characters: $name");return trim($v);}
function mdvalidate($m){
 mdneed(is_array($m)&&!array_is_list($m),'Metadata must be an object');
 $fields=['title'=>240,'description'=>6000,'version'=>80,'publisher'=>240,'contact'=>320,'license'=>2000,'update_frequency'=>240,'spatial_coverage'=>1000,'temporal_coverage'=>1000,'data_mode'=>20];
 mdneed(!array_diff(array_keys($m),array_merge(array_keys($fields),['keywords','schema'])),'Unknown metadata field; do not submit credentials or source paths');
 $v=[];foreach($fields as $k=>$max)$v[$k]=mdtext($m[$k]??null,$k,$max);
 mdneed(in_array($v['data_mode'],['synthetic','snapshot','live'],true),'Invalid data_mode');
 mdneed(is_array($m['keywords']??null)&&array_is_list($m['keywords'])&&count($m['keywords'])>=1&&count($m['keywords'])<=12,'1-12 keywords required');
 $v['keywords']=array_map(fn($x)=>mdtext($x,'keyword',120),$m['keywords']);
 $s=$m['schema']??null;mdneed(is_array($s)&&($s['type']??'')==='array'&&!array_diff(array_keys($s),['type','fields']),'Schema must describe a JSON array');
 mdneed(is_array($s['fields']??null)&&array_is_list($s['fields'])&&count($s['fields'])>=1&&count($s['fields'])<=64,'1-64 schema fields required');
 $names=[];$f=[];foreach($s['fields'] as $field){
  mdneed(is_array($field)&&!array_diff(array_keys($field),['name','type','description','required']),'Invalid schema field');
  $name=mdtext($field['name']??null,'field name',80);mdneed(preg_match('/^[A-Za-z][A-Za-z0-9_]*$/',$name)&&!in_array($name,$names,true),'Invalid or duplicate field name');$names[]=$name;
  $type=$field['type']??'';mdneed(in_array($type,['string','number','integer','boolean','array','object'],true),'Invalid field type');mdneed(is_bool($field['required']??null),'required must be boolean');
  $f[]=['name'=>$name,'type'=>$type,'description'=>mdtext($field['description']??null,'field description',1000),'required'=>$field['required']];
 }
 $id=array_values(array_filter($f,fn($x)=>$x['name']==='TMSEventID'));mdneed(count($id)===1&&$id[0]['required']&&$id[0]['type']==='string','TMS requires string TMSEventID');
 $v['schema']=['type'=>'array','fields'=>$f];return $v;
}
function mdrow($r){$r['metadata']=json_decode($r['metadata_json'],true);unset($r['metadata_json']);$r['id']=(int)$r['id'];$r['provider_machine_id']=(int)$r['provider_machine_id'];$r['product_id']=101;$r['version_id']=201;return $r;}
function mdactive($id,$provider){$s=mdq('SELECT m.* FROM machine_accounts m LEFT JOIN edc_demo_providers p ON p.machine_id=m.thisid WHERE m.thisid=? AND m.isopen=1 AND '.($provider?'(p.machine_id IS NOT NULL OR m.thisid=11)':'(p.machine_id IS NULL AND m.thisid<>11)'),[$id])->fetch(PDO::FETCH_ASSOC);mdneed($s,'Identity disabled or incorrect role');return $s;}
function mdlist($public=false,$provider=null){
 $where=$public?"WHERE d.status='approved' AND m.isopen=1":($provider!==null?'WHERE d.provider_machine_id=?':'');
 $rows=mdq("SELECT d.*,m.thisname AS provider_name,m.isopen AS provider_enabled FROM edc_metadata d JOIN machine_accounts m ON m.thisid=d.provider_machine_id $where ORDER BY d.id DESC",$provider!==null&&!$public?[$provider]:[])->fetchAll(PDO::FETCH_ASSOC);
 return array_map(function($r)use($public){$r=mdrow($r);if($public)unset($r['review_note']);return $r;},$rows);
}
function mdrequests($consumer=null){
 $rows=mdq('SELECT r.*,m.thisname AS consumer_name,c.status AS contract_status,c.expired_at,d.metadata_json,d.metadata_hash,d.provider_machine_id FROM edc_catalog_requests r JOIN machine_accounts m ON m.thisid=r.consumer_machine_id JOIN edc_metadata d ON d.id=r.metadata_id LEFT JOIN gaia_contracts c ON c.thisid=r.contract_id '.($consumer===null?'':'WHERE r.consumer_machine_id=? ').'ORDER BY r.id DESC',$consumer===null?[]:[$consumer])->fetchAll(PDO::FETCH_ASSOC);
 foreach($rows as &$r){$r['reviews']=mdq('SELECT actor,role,decision,note,created_at FROM edc_contract_reviews WHERE request_id=? ORDER BY id',[$r['id']])->fetchAll(PDO::FETCH_ASSOC);$r['metadata']=json_decode($r['metadata_json'],true);unset($r['metadata_json']);}return $rows;
}
function mdmachine($action,$machine,$provider,$in){global $pdo;
 if($action==='provider_requests'){
  mdneed($provider,'Provider role required');return ['requests'=>array_values(array_filter(mdrequests(),fn($r)=>(int)$r['provider_machine_id']===$machine))];
 }
 if($action==='provider_decision'){
  mdneed($provider,'Provider role required');$id=(int)($in['request_id']??0);$decision=$in['decision']??'';$note=mdtext($in['note']??null,'confirmation note',2000);
  mdneed(in_array($decision,['confirmed','rejected'],true),'Invalid Provider decision');
  $pdo->beginTransaction();try{
   $r=mdq('SELECT r.*,d.provider_machine_id,d.status AS metadata_status FROM edc_catalog_requests r JOIN edc_metadata d ON d.id=r.metadata_id WHERE r.id=? FOR UPDATE',[$id])->fetch(PDO::FETCH_ASSOC);
   mdneed($r&&(int)$r['provider_machine_id']===$machine,'Request belongs to another Provider');mdactive($machine,true);
   mdneed($r['status']==='pending','Request is not awaiting Provider confirmation');mdneed($r['metadata_status']==='approved','Product no longer published');
   mdq('UPDATE edc_catalog_requests SET status=? WHERE id=?',[$decision,$id]);
   mdq('INSERT INTO edc_contract_reviews(request_id,actor,role,decision,note) VALUES(?,?,?,?,?)',[$id,$in['_actor']??('machine:'.$machine),'provider',$decision,$note]);
   $pdo->commit();return ['id'=>$id,'status'=>$decision,'contract_id'=>null];
  }catch(Throwable $e){if($pdo->inTransaction())$pdo->rollBack();throw $e;}
 }
 if($action==='catalog')return ['items'=>mdlist(true)];
 if($action==='metadata_submissions'){mdneed($provider,'Provider role required');return ['submissions'=>mdlist(false,$machine),'reviews'=>mdq('SELECT v.* FROM edc_metadata_reviews v JOIN edc_metadata d ON d.id=v.metadata_id WHERE d.provider_machine_id=? ORDER BY v.id',[$machine])->fetchAll(PDO::FETCH_ASSOC)];}
 if($action==='metadata_submit'){
  mdneed($provider,'Provider role required');mdneed(strlen(json_encode($in))<=32768,'Metadata exceeds 32 KiB');$m=mdvalidate($in['metadata']??null);$json=json_encode($m,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES|JSON_THROW_ON_ERROR);$hash=hash('sha256',$json);
  mdq('INSERT INTO edc_metadata(provider_machine_id,metadata_json,metadata_hash) VALUES(?,?,?) ON DUPLICATE KEY UPDATE id=LAST_INSERT_ID(id)',[$machine,$json,$hash]);
  return mdrow(mdq('SELECT * FROM edc_metadata WHERE provider_machine_id=? AND metadata_hash=?',[$machine,$hash])->fetch(PDO::FETCH_ASSOC));
 }
 mdneed(!$provider,'Consumer role required');
 if($action==='contract_requests')return ['requests'=>mdrequests($machine)];
 if($action==='contract_request'){
  $id=(int)($in['metadata_id']??0);$purpose=mdtext($in['purpose']??null,'purpose',2000);$days=(int)($in['days']??7);mdneed($days>=1&&$days<=30,'Validity must be 1-30 days');
  $pdo->beginTransaction();try{
   $d=mdq('SELECT * FROM edc_metadata WHERE id=? FOR UPDATE',[$id])->fetch(PDO::FETCH_ASSOC);mdneed($d&&$d['status']==='approved','Product is not published');mdactive($d['provider_machine_id'],true);mdneed($machine!==22||(int)$d['provider_machine_id']===11,'Cloud Consumer uses the cloud Provider catalog');
   $old=mdq("SELECT r.* FROM edc_catalog_requests r LEFT JOIN gaia_contracts c ON c.thisid=r.contract_id WHERE r.metadata_id=? AND r.consumer_machine_id=? AND (r.status IN ('pending','confirmed') OR (r.status='approved' AND c.status=1 AND c.expired_at>NOW())) ORDER BY r.id DESC LIMIT 1",[$id,$machine])->fetch(PDO::FETCH_ASSOC);
   if($old){$pdo->commit();return $old;}
   mdq('INSERT INTO edc_catalog_requests(metadata_id,consumer_machine_id,purpose,days) VALUES(?,?,?,?)',[$id,$machine,$purpose,$days]);$rid=(int)$pdo->lastInsertId();mdq('INSERT INTO edc_contract_reviews(request_id,actor,role,decision,note) VALUES(?,?,?,?,?)',[$rid,$in['_actor']??('machine:'.$machine),'consumer','submitted',$purpose]);$pdo->commit();return ['id'=>$rid,'metadata_id'=>$id,'status'=>'pending','contract_id'=>null];
  }catch(Throwable $e){if($pdo->inTransaction())$pdo->rollBack();throw $e;}
 }
 throw new InvalidArgumentException('Unsupported metadata action');
}
function mdadmin($in){global $pdo;$a=$in['action'];
 if($a==='metadata_queue')return ['submissions'=>mdlist(),'reviews'=>mdq('SELECT * FROM edc_metadata_reviews ORDER BY id DESC')->fetchAll(PDO::FETCH_ASSOC)];
 if($a==='request_queue')return ['requests'=>mdrequests()];
 if($a==='catalog_list')return ['items'=>mdlist(true)];
 $note=mdtext($in['note']??null,'review note',2000);$decision=$in['decision']??'';
 $pdo->beginTransaction();try{
  if($a==='review_metadata'){
   mdneed(in_array($decision,['approved','rejected','withdrawn'],true),'Invalid decision');$id=(int)($in['metadata_id']??0);
   $d=mdq('SELECT * FROM edc_metadata WHERE id=? FOR UPDATE',[$id])->fetch(PDO::FETCH_ASSOC);mdneed($d,'Unknown submission');
   if($d['status']===$decision){$pdo->commit();return mdrow($d);}
   mdneed($decision==='withdrawn'?$d['status']==='approved':$d['status']==='pending','Submission already reviewed; submit a new revision');
   if($decision==='approved'){mdactive($d['provider_machine_id'],true);mdvalidate(json_decode($d['metadata_json'],true));}
   mdq('UPDATE edc_metadata SET status=?,review_note=?,reviewed_at=NOW() WHERE id=?',[$decision,$note,$id]);
   mdq("INSERT INTO edc_metadata_reviews(metadata_id,decision,note,reviewer) VALUES(?,?,?,'workbench-admin')",[$id,$decision,$note]);$pdo->commit();return ['id'=>$id,'status'=>$decision];
  }
  mdneed($a==='review_request'&&in_array($decision,['approved','rejected'],true),'Invalid request decision');
  $id=(int)($in['request_id']??0);$r=mdq('SELECT * FROM edc_catalog_requests WHERE id=? FOR UPDATE',[$id])->fetch(PDO::FETCH_ASSOC);mdneed($r,'Unknown request');
  if($r['status']===$decision){$pdo->commit();return $r;}
  mdneed($r['status']==='confirmed','Provider confirmation required before intermediary review');$cid=null;
  if($decision==='approved'){
   $d=mdq('SELECT * FROM edc_metadata WHERE id=? FOR UPDATE',[$r['metadata_id']])->fetch(PDO::FETCH_ASSOC);mdneed($d&&$d['status']==='approved','Product no longer published');
   mdactive($d['provider_machine_id'],true);$m=mdactive($r['consumer_machine_id'],false);$days=(int)$r['days'];
   mdq("INSERT INTO gaia_subscriptions(product_id,version_id,applicant_org_id,provider_org_id,applied_actions,applied_constraints,status,approved_at) VALUES(101,201,?,1,'[\"query\"]','{}',1,NOW())",[$m['owner_id']]);$application=(int)$pdo->lastInsertId();
   $policy=json_encode(['@type'=>'Agreement','assigner'=>(int)$d['provider_machine_id']===11?'urn:connector:provider':'urn:connector:provider:'.$d['provider_machine_id'],'assignee'=>(int)$r['consumer_machine_id']===22?'urn:connector:consumer':'urn:connector:consumer:'.$r['consumer_machine_id'],'permission'=>[['action'=>'use']],'metadataHash'=>$d['metadata_hash']]);
   $snapshot=json_encode(['request_id'=>$id,'purpose'=>$r['purpose'],'metadata_id'=>(int)$r['metadata_id'],'cloud_demo'=>(int)$d['provider_machine_id']===11&&(int)$r['consumer_machine_id']===22]);
   mdq("INSERT INTO gaia_contracts(application_id,product_id,version_id,provider_org_id,applicant_org_id,contract_duration_days,effective_at,expired_at,allowed_actions,constraints,prohibited_actions,version_snapshot,application_snapshot,odrl_agreement_json,status) VALUES(?,101,201,1,?,?,DATE_SUB(NOW(),INTERVAL 1 MINUTE),DATE_ADD(NOW(),INTERVAL ? DAY),'[\"query\"]','{}','[]',?,?,?,1)",[$application,$m['owner_id'],$days,$days,$d['metadata_json'],$snapshot,$policy]);$cid=(int)$pdo->lastInsertId();
   if((int)$d['provider_machine_id']!==11)mdq('INSERT INTO edc_demo_contract_routes(contract_id,provider_machine_id) VALUES(?,?)',[$cid,$d['provider_machine_id']]);
   mdq('INSERT INTO edc_contract_metadata(contract_id,metadata_id,metadata_hash,metadata_snapshot,request_id) VALUES(?,?,?,?,?)',[$cid,$r['metadata_id'],$d['metadata_hash'],$d['metadata_json'],$id]);
  }
  mdq('UPDATE edc_catalog_requests SET status=?,review_note=?,reviewed_at=NOW(),contract_id=? WHERE id=?',[$decision,$note,$cid,$id]);mdq('INSERT INTO edc_contract_reviews(request_id,actor,role,decision,note) VALUES(?,?,?,?,?)',[$id,$in['_actor']??'intermediary','intermediary',$decision,$note]);$pdo->commit();return ['id'=>$id,'status'=>$decision,'contract_id'=>$cid,'machine_id'=>(int)$r['consumer_machine_id'],'org_id'=>(int)($m['owner_id']??0),'provider_machine_id'=>(int)($d['provider_machine_id']??0)];
 }catch(Throwable $e){if($pdo->inTransaction())$pdo->rollBack();throw $e;}
}
