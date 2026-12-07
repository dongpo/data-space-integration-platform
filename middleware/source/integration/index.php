<?php
// EDC integration API: existing platform identity authentication and contract ownership apply.
require_once dirname(__DIR__) . '/adm/config/config.php';
require_once dirname(__DIR__) . '/adm/config/share.php';
require_once dirname(__DIR__) . '/adm/config/Response.php';
require_once dirname(__DIR__) . '/adm/config/TokenAuth.php';
$pdo = new PDO('mysql:host='.$dbhost.';dbname='.$dbname.';charset=utf8mb4', $dbuser, $dbpass, [PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION]);
$payload = requireToken();
$org = (int)getOrgIdFromToken($payload);
$input = json_decode(file_get_contents('php://input'), true) ?: [];
$machineId=(int)substr(strrchr((string)($payload['sub']??''), ':'),1);
$ms=$pdo->prepare('SELECT thisid,owner_id,isopen FROM machine_accounts WHERE thisid=?');
$ms->execute([$machineId]);$machine=$ms->fetch(PDO::FETCH_ASSOC);
if(!$machine || (int)$machine['isopen']!==1 || (int)$machine['owner_id']!==$org) errorResponse(1055,403,'forbidden','Machine identity is disabled.');
$ps=$pdo->prepare('SELECT machine_id FROM edc_demo_providers WHERE machine_id=?');$ps->execute([$machineId]);$isProvider=(bool)$ps->fetchColumn();
require_once __DIR__.'/metadata.php';
$metadataActions=['catalog'=>'GET','metadata_submissions'=>'GET','metadata_submit'=>'POST','contract_requests'=>'GET','contract_request'=>'POST','provider_requests'=>'GET','provider_decision'=>'POST'];
$metadataAction=$_GET['action']??'';
if(isset($metadataActions[$metadataAction])) {
 if($_SERVER['REQUEST_METHOD']!==$metadataActions[$metadataAction])errorResponse(1050,405,'method_not_allowed','Incorrect method');
 try {$input['_actor']='machine:'.$machineId;successResponse(mdmachine($metadataAction,$machineId,$isProvider,$input));}
 catch(InvalidArgumentException $e){errorResponse(1025,400,'invalid_request',$e->getMessage());}
}
if(($_GET['action']??'')==='provider_lookup') {
 $pid=(int)($_GET['provider_machine_id']??0);
 $q=$pdo->prepare('SELECT p.machine_id FROM edc_demo_providers p JOIN machine_accounts m ON m.thisid=p.machine_id WHERE p.machine_id=? AND m.isopen=1');$q->execute([$pid]);
 if(!$q->fetchColumn())errorResponse(1055,403,'forbidden','Provider disabled or unknown');
 successResponse(['machine_id'=>$pid,'participant_id'=>'urn:connector:provider:'.$pid]);
}
if(($_GET['action']??'')==='provider_contracts') {
 if(!$isProvider)errorResponse(1055,403,'forbidden','Provider role required');
 $q=$pdo->prepare('SELECT c.thisid AS contract_id,c.product_id,c.version_id,c.provider_org_id,c.applicant_org_id,c.status,c.effective_at,c.expired_at,cm.metadata_id,cm.metadata_hash,cm.metadata_snapshot FROM gaia_contracts c JOIN edc_demo_contract_routes r ON r.contract_id=c.thisid LEFT JOIN edc_contract_metadata cm ON cm.contract_id=c.thisid WHERE r.provider_machine_id=? AND c.status=1 AND c.expired_at>NOW()');$q->execute([$machineId]);
 successResponse(['contracts'=>$q->fetchAll(PDO::FETCH_ASSOC)]);
}
if(($_GET['action']??'')==='identity' && $_SERVER['REQUEST_METHOD']==='GET') {
 successResponse(['machine_id'=>$machineId,'org_id'=>$org,'role'=>$isProvider?'provider':'consumer','participant_id'=>$isProvider?'urn:connector:provider:'.$machineId:($machineId===22?'urn:connector:consumer':($machineId===11?'urn:connector:provider':'urn:connector:consumer:'.$machineId))]);
}
$id = (int)($_GET['contract_id'] ?? $input['contract_id'] ?? 0);
$stmt = $pdo->prepare('SELECT * FROM gaia_contracts WHERE thisid = ?');
$stmt->execute([$id]); $contract = $stmt->fetch(PDO::FETCH_ASSOC);
if (!$contract || $org <= 0 || !in_array($org, [(int)$contract['provider_org_id'],(int)$contract['applicant_org_id']], true)) {
    errorResponse(1055,403,'forbidden','Caller is not a party to the contract.');
}
$route=$pdo->prepare('SELECT provider_machine_id FROM edc_demo_contract_routes WHERE contract_id=?');$route->execute([$id]);$providerMachine=(int)($route->fetchColumn()?:0);
if($isProvider && $providerMachine!==$machineId)errorResponse(1055,403,'forbidden','Contract belongs to another Provider');
$providerEnabled=true;
if($providerMachine){$pe=$pdo->prepare('SELECT isopen FROM machine_accounts WHERE thisid=?');$pe->execute([$providerMachine]);$providerEnabled=(int)$pe->fetchColumn()===1;}
$action = $_GET['action'] ?? 'eligibility';
if ($action === 'eligibility' && $_SERVER['REQUEST_METHOD'] === 'GET') {
    $start = strtotime($contract['effective_at']); $end = strtotime($contract['expired_at']);
    $members=$pdo->prepare('SELECT thisid FROM machine_accounts WHERE owner_id=? AND isopen=1');
    $members->execute([(int)$contract['applicant_org_id']]);$participants=[];
    foreach($members->fetchAll(PDO::FETCH_COLUMN) as $member) $participants[]=(int)$member===22?'urn:connector:consumer':'urn:connector:consumer:'.$member;
    successResponse([
      'metadata'=>($mr=mdq('SELECT metadata_id,metadata_hash,metadata_snapshot FROM edc_contract_metadata WHERE contract_id=?',[$id])->fetch(PDO::FETCH_ASSOC))?['id'=>(int)$mr['metadata_id'],'sha256'=>$mr['metadata_hash'],'description'=>json_decode($mr['metadata_snapshot'],true)]:null,
      'provider_machine_id'=>$providerMachine,'provider_participant'=>$providerMachine?'urn:connector:provider:'.$providerMachine:'urn:connector:provider','consumer_participants'=>$participants,
      'active'=>$providerEnabled && (int)$contract['status']===1 && $start <= time() && $end > time(),
      'contract_id'=>(int)$contract['thisid'], 'product_id'=>(int)$contract['product_id'],
      'version_id'=>(int)$contract['version_id'], 'provider_org_id'=>(int)$contract['provider_org_id'],
      'applicant_org_id'=>(int)$contract['applicant_org_id'], 'effective_at_epoch'=>$start, 'expired_at_epoch'=>$end,
      'allowed_actions'=>json_decode($contract['allowed_actions'] ?: '[]',true),
      'constraints'=>json_decode($contract['constraints'] ?: '{}',true),
      'policy_hash'=>hash('sha256',$contract['odrl_agreement_json'])
    ]);
}
if ($action === 'exchange_reports' && $_SERVER['REQUEST_METHOD'] === 'GET') {
    $exchange=(string)($_GET['exchange_id'] ?? '');
    if (!preg_match('/^[a-f0-9-]{36}$/',$exchange)) errorResponse(1025,400,'invalid_request','Invalid exchange identifier.');
    $s=$pdo->prepare('SELECT exchange_id,reporter_type,edc_transfer_process_id,edc_agreement_id,payload_hash,bytes_transferred,created_at FROM gaia_edc_exchange_reports WHERE contract_id=? AND exchange_id=? ORDER BY reporter_type');
    $s->execute([$id,$exchange]);
    successResponse(['contract_id'=>$id,'reports'=>$s->fetchAll(PDO::FETCH_ASSOC)]);
}
if ($action === 'audit' && $_SERVER['REQUEST_METHOD'] === 'POST') {
    $exchange = (string)($input['exchange_id'] ?? ''); $role = (string)($input['reporter_type'] ?? '');
    $hash = strtolower((string)($input['payload_hash'] ?? '')); $did = (string)($payload['sub'] ?? '');
    $transfer = (string)($input['edc_transfer_process_id'] ?? '');
    $agreement = (string)($input['edc_agreement_id'] ?? '');
    $size = $input['bytes_transferred'] ?? null;
    $expected = $role === 'PROVIDER' ? (int)$contract['provider_org_id'] : ($role === 'CONSUMER' ? (int)$contract['applicant_org_id'] : 0);
    if (!$expected || $org !== $expected || !preg_match('/^[a-f0-9-]{36}$/',$exchange) || !preg_match('/^[a-f0-9]{64}$/',$hash) || !is_int($size) || $size < 0 || strlen($transfer)<1 || strlen($transfer)>128 || strlen($agreement)<1 || strlen($agreement)>128) {
      errorResponse(1025,400,'invalid_report','Invalid or unauthorized exchange report.');
    }
    $pdo->beginTransaction();
    try {
      $s=$pdo->prepare('INSERT INTO gaia_edc_exchange_reports (contract_id,exchange_id,reporter_type,reporter_did,edc_transfer_process_id,edc_agreement_id,payload_hash,bytes_transferred) VALUES (?,?,?,?,?,?,?,?)');
      $s->execute([$id,$exchange,$role,$did,$transfer,$agreement,$hash,$size]);
      $pdo->commit();
    } catch (PDOException $e) {
      $pdo->rollBack();
      if ($e->getCode() !== '23000') errorResponse(1062,500,'server_error','Could not record exchange.');
      $s=$pdo->prepare('SELECT * FROM gaia_edc_exchange_reports WHERE contract_id=? AND exchange_id=? AND reporter_type=?');
      $s->execute([$id,$exchange,$role]);$old=$s->fetch(PDO::FETCH_ASSOC);
      if (!$old || !hash_equals($old['payload_hash'],$hash) || (int)$old['bytes_transferred']!==$size || $old['reporter_did']!==$did || $old['edc_transfer_process_id']!==$transfer || $old['edc_agreement_id']!==$agreement) {
        errorResponse(1063,409,'conflicting_report','Exchange report conflicts with the stored report.');
      }
    }
    $s=$pdo->prepare('SELECT reporter_type,payload_hash,bytes_transferred,edc_transfer_process_id,edc_agreement_id FROM gaia_edc_exchange_reports WHERE contract_id=? AND exchange_id=?');
    $s->execute([$id,$exchange]);$rows=$s->fetchAll(PDO::FETCH_ASSOC);
    $state='PENDING_COUNTERPARTY';
    if(count($rows)===2) $state=hash_equals($rows[0]['payload_hash'],$rows[1]['payload_hash']) && (int)$rows[0]['bytes_transferred']===(int)$rows[1]['bytes_transferred'] && $rows[0]['edc_transfer_process_id']===$rows[1]['edc_transfer_process_id'] && $rows[0]['edc_agreement_id']===$rows[1]['edc_agreement_id'] ? 'MATCHED':'DISCREPANCY';
    successResponse(['contract_id'=>$id,'exchange_id'=>$exchange,'verification_status'=>$state]);
}
errorResponse(1050,405,'method_not_allowed','Unsupported integration action or method.');
