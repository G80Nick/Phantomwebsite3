<?php
declare(strict_types=1);

// This app requires server-enforced authentication (cPanel Directory Privacy).
// Never replace REMOTE_USER with a value from a request header.
header('Cache-Control: no-store, private');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header('Referrer-Policy: no-referrer');
header('X-Robots-Tag: noindex, nofollow, noarchive');
header("Permissions-Policy: camera=(), microphone=(), geolocation=()");
header("Content-Security-Policy: default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
header('Content-Type: text/html; charset=UTF-8');
function fail(int $status, string $message): never {
    http_response_code($status);
    echo '<!doctype html><meta charset="utf-8"><title>Phantom Admin</title><h1>Phantom Admin</h1><p>' . htmlspecialchars($message, ENT_QUOTES, 'UTF-8') . '</p>';
    exit;
}
if (empty($_SERVER['HTTPS']) || strtolower((string)$_SERVER['HTTPS']) === 'off') {
    fail(403, 'Secure HTTPS access is required.');
}
$identity = $_SERVER['REMOTE_USER'] ?? $_SERVER['REDIRECT_REMOTE_USER'] ?? '';
if (!is_string($identity) || $identity === '') {
    fail(403, 'Private access is required. Configure cPanel Directory Privacy and sign in.');
}
if (!in_array($_SERVER['REQUEST_METHOD'] ?? '', ['GET','POST'], true)) fail(405, 'Method not allowed.');
ini_set('display_errors', '0');
ini_set('session.use_strict_mode', '1');
ini_set('session.use_only_cookies', '1');
session_name('phantom_admin_session');
$cookiePath = rtrim(str_replace('\\', '/', dirname($_SERVER['SCRIPT_NAME'] ?? '/admin/index.php')), '/') . '/';
session_set_cookie_params(['lifetime'=>0,'path'=>$cookiePath,'secure'=>true,'httponly'=>true,'samesite'=>'Strict']);
if (!session_start()) fail(503, 'Private session storage is unavailable.');
if (($_SESSION['identity'] ?? null) !== $identity || time() - (int)($_SESSION['last'] ?? 0) > 1800) {
    $_SESSION = [];
    if (!session_regenerate_id(true)) fail(503, 'Private session could not be initialized.');
    $_SESSION['identity'] = $identity;
    $_SESSION['csrf'] = bin2hex(random_bytes(32));
}
$_SESSION['last'] = time();
$csrf = $_SESSION['csrf'];

function e(mixed $v): string { return htmlspecialchars((string)$v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
function input(string $key, int $max, bool $required=false): string {
    $v = $_POST[$key] ?? '';
    if (!is_string($v) || strlen($v)>$max || !preg_match('//u', $v)) throw new InvalidArgumentException('One or more fields are too long or invalid.');
    $v=trim($v);
    if ($required && $v==='') throw new InvalidArgumentException('Please enter the required fields.');
    return $v;
}
function money(string $key): int {
    $v=input($key, 14);
    if ($v==='') return 0;
    if (!preg_match('/^\d{1,8}(?:\.\d{1,2})?$/D',$v)) throw new InvalidArgumentException('Enter a valid dollar amount (up to two decimal places).');
    $p=explode('.',$v,2);
    return ((int)$p[0])*100+(int)str_pad($p[1]??'',2,'0');
}
function cash(int $cents): string { return '$'.number_format($cents/100,2); }
function dollars(int $cents): string { return number_format($cents/100,2,'.',''); }
function dateValue(string $v): bool {
    if ($v==='') return true;
    if (!preg_match('/^\d{4}-\d{2}-\d{2}$/D',$v)) return false;
    $d=DateTimeImmutable::createFromFormat('!Y-m-d',$v);
    return $d!==false && $d->format('Y-m-d')===$v;
}

// Fail closed if this installation isn't below public_html. The account-private
// data folder must be a sibling of public_html, never a folder inside it.
$dir = str_replace('\\','/', __DIR__);
$match = strpos($dir, '/public_html/');
if ($match === false) fail(503, 'Installation requires a directory under public_html. Ask the administrator to configure the private storage location.');
$accountRoot = realpath(substr($dir,0,$match));
$publicRoot = realpath(substr($dir,0,$match).'/public_html');
if ($accountRoot===false || $publicRoot===false) fail(503,'Private storage is unavailable.');
$storage = $accountRoot . '/.phantom-admin-data';
if (is_link($storage) || (!is_dir($storage) && !@mkdir($storage,0700) && !is_dir($storage))) fail(503,'Could not create the private data folder.');
$realStorage=realpath($storage);
if ($realStorage!==$storage || str_starts_with($realStorage,$publicRoot.'/') || $realStorage===$publicRoot || !@chmod($storage,0700)) fail(503,'Private storage is not safely configured.');
$stateFile=$storage.'/projects.json';
$lockFile=$storage.'/projects.lock';
function transact(callable $fn, bool $write=false): mixed {
    global $storage,$stateFile,$lockFile;
    if (is_link($stateFile) || is_link($lockFile)) throw new RuntimeException('Invalid storage.');
    $lock=fopen($lockFile,'c');
    if (!$lock) throw new RuntimeException('Storage unavailable.');
    @chmod($lockFile,0600);
    try {
        if (!flock($lock,$write?LOCK_EX:LOCK_SH)) throw new RuntimeException('Storage unavailable.');
        $raw=is_file($stateFile)?file_get_contents($stateFile):'[]';
        if ($raw===false) throw new RuntimeException('Storage unavailable.');
        $rows=json_decode($raw,true,512,JSON_THROW_ON_ERROR);
        if (!is_array($rows) || !array_is_list($rows)) throw new RuntimeException('Invalid storage.');
        $result=$fn($rows);
        if ($write) {
            $temp=tempnam($storage,'.tmp-');
            if ($temp===false) throw new RuntimeException('Storage unavailable.');
            try {
                if (!chmod($temp,0600)) throw new RuntimeException('Could not protect storage.');
                $json=json_encode($rows,JSON_THROW_ON_ERROR|JSON_UNESCAPED_UNICODE|JSON_PRETTY_PRINT);
                if (file_put_contents($temp,$json)!==strlen($json) || !rename($temp,$stateFile)) throw new RuntimeException('Could not save.');
            } finally { if (is_file($temp)) @unlink($temp); }
        }
        return $result;
    } finally { flock($lock,LOCK_UN); fclose($lock); }
}
$statuses=['New lead','Quoted','Booked','In progress','Delivered','Archived'];
$services=['Real estate','Automotive','Drone','3D virtual tour','Commercial','Custom'];
$error='';
if ($_SERVER['REQUEST_METHOD']==='POST') {
    $provided=$_POST['csrf']??'';
    if (!is_string($provided)||!hash_equals($csrf,$provided)) fail(403,'Session expired. Reload the page and try again.');
    try {
        $id=input('id',32);
        if ($id!==''&&!preg_match('/^[a-f0-9]{32}$/D',$id)) throw new InvalidArgumentException('Invalid project.');
        $name=input('name',120,true);
        $email=input('email',254);
        if ($email!=='' && !filter_var($email,FILTER_VALIDATE_EMAIL)) throw new InvalidArgumentException('Enter a valid email address.');
        $service=input('service',50,true);
        $status=input('status',50,true);
        $shoot=input('shoot_date',10);
        if (!in_array($service,$services,true)||!in_array($status,$statuses,true)||!dateValue($shoot)) throw new InvalidArgumentException('Choose a valid service, status and date.');
        $quoted=money('quoted'); $paid=money('paid');
        $details=input('details',5000);
        $record=['id'=>$id?:bin2hex(random_bytes(16)),'name'=>$name,'email'=>$email,'service'=>$service,'status'=>$status,'shoot_date'=>$shoot,'quoted'=>$quoted,'paid'=>$paid,'details'=>$details,'updated'=>gmdate('c')];
        transact(function(array &$rows)use($record,$id):void {
            if ($id==='') { $record['created']=gmdate('c'); $rows[]=$record; return; }
            foreach($rows as &$row) if($row['id']===$id){$record['created']=$row['created'];$row=$record;return;}
            throw new InvalidArgumentException('Project not found.');
        },true);
        $_SESSION['flash']='Project saved.';
        header('Location: ./',true,303); exit;
    } catch(InvalidArgumentException $ex) { $error=$ex->getMessage(); }
      catch(Throwable $ex) { error_log('Phantom admin storage operation failed.'); $error='Could not save the project. Please try again.'; }
}
try { $rows=transact(fn(array $r):array=>$r); }
catch(Throwable $ex){ error_log('Phantom admin storage read failed.'); fail(503,'Private project storage is unavailable.'); }
$flash=$_SESSION['flash']??''; unset($_SESSION['flash']);
$editId=$_GET['edit']??'';
if(!is_string($editId)) $editId='';
$edit=null;
foreach($rows as $r) if($r['id']===$editId) $edit=$r;
$active=array_values(array_filter($rows,fn($r)=>$r['status']!=='Archived'));
$today=(new DateTimeImmutable('today',new DateTimeZone('America/Detroit')))->format('Y-m-d');
$leads=count(array_filter($active,fn($r)=>in_array($r['status'],['New lead','Quoted'],true)));
$upcoming=array_values(array_filter($active,fn($r)=>in_array($r['status'],['Booked','In progress'],true)&&$r['shoot_date']!==''&&$r['shoot_date']>=$today));
usort($upcoming,fn($a,$b)=>strcmp($a['shoot_date'],$b['shoot_date']));
$paidTotal=array_sum(array_column($rows,'paid'));
$openBalance=array_sum(array_map(fn($r)=>max(0,$r['quoted']-$r['paid']),array_filter($active,fn($r)=>in_array($r['status'],['Booked','In progress','Delivered'],true))));
$filter=$_GET['status']??'';
if(!is_string($filter)||!in_array($filter,$statuses,true)) $filter='';
$visible=array_values(array_filter($rows,fn($r)=>$filter!==''?$r['status']===$filter:$r['status']!=='Archived'));
usort($visible,fn($a,$b)=>strcmp($b['updated'],$a['updated']));
$defaults=['id'=>'','name'=>'','email'=>'','service'=>'Real estate','status'=>'New lead','shoot_date'=>'','quoted'=>0,'paid'=>0,'details'=>''];
$form=$edit??$defaults;
if($error!=='') foreach(['id','name','email','service','status','shoot_date','details'] as $k) if(isset($_POST[$k])&&is_string($_POST[$k])) $form[$k]=$_POST[$k];
?>
<!doctype html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Phantom 3D Views | Admin</title><link rel="stylesheet" href="admin.css"></head>
<body>
<header class="top"><div class="brand"><img src="../phantom-logo-mark-blue.png" alt="" width="44" height="44"><div><strong>PHANTOM<span>·</span>VIEWS</strong><small>PRIVATE ADMINISTRATION</small></div></div><a href="../" class="visit">View website ↗</a></header>
<main>
<div class="intro"><div><p class="eyebrow">PHANTOM 3D VIEWS</p><h1>Business overview</h1><p>Manage inquiries, shoots and project payments.</p></div><div class="private"><span></span> Private access</div></div>
<?php if($flash!==''):?><div class="notice" role="status"><?=e($flash)?></div><?php endif;?>
<?php if($error!==''):?><div class="notice error" role="alert"><?=e($error)?></div><?php endif;?>
<section class="metrics" aria-label="Business totals">
<div class="metric"><small>Open leads</small><strong><?=e($leads)?></strong><span>New inquiries and quotes</span></div>
<div class="metric"><small>Upcoming shoots</small><strong><?=e(count($upcoming))?></strong><span>Scheduled and in progress</span></div>
<div class="metric"><small>Payments recorded</small><strong><?=e(cash((int)$paidTotal))?></strong><span>Lifetime, manually recorded</span></div>
<div class="metric"><small>Outstanding balance</small><strong><?=e(cash((int)$openBalance))?></strong><span>Booked, active and delivered</span></div>
</section>
<div class="layout">
<section class="panel schedule"><div class="panel-head"><div><h2>Upcoming shoots</h2><p>Bookings from today onward.</p></div><span class="count"><?=e(count($upcoming))?></span></div>
<?php if(!$upcoming):?><div class="empty"><div class="empty-icon">CAL</div><strong>No upcoming shoots</strong><p>Set a shoot date on a booked project to populate your schedule.</p></div>
<?php else: ?><div class="agenda"><?php foreach(array_slice($upcoming,0,8) as $r):?><a class="appointment" href="?edit=<?=e($r['id'])?>#project-form"><div class="date"><?=e(date('M j',strtotime($r['shoot_date'])))?></div><div><strong><?=e($r['name'])?></strong><small><?=e($r['service'])?></small></div><span class="state"><?=e($r['status'])?></span></a><?php endforeach;?></div><?php endif;?>
</section>
<section class="panel form-panel" id="project-form"><div class="panel-head"><div><h2><?=$edit?'Edit project':'Add project'?></h2><p>Record a lead or an existing booking.</p></div><?php if($edit):?><a href="./#project-form">New</a><?php endif;?></div>
<form method="post" action="<?=$edit?'?edit='.e($edit['id']).'#project-form':'#project-form'?>">
<input type="hidden" name="csrf" value="<?=e($csrf)?>"><input type="hidden" name="id" value="<?=e($form['id'])?>">
<label>Client / project name<input name="name" required maxlength="120" value="<?=e($form['name'])?>" placeholder="Client or property name"></label>
<label>Email (optional)<input name="email" type="email" maxlength="254" value="<?=e($form['email'])?>" placeholder="client@example.com"></label>
<div class="field-row"><label>Service<select name="service"><?php foreach($services as $s):?><option <?=$form['service']===$s?'selected':''?>><?=e($s)?></option><?php endforeach;?></select></label>
<label>Status<select name="status"><?php foreach($statuses as $s):?><option <?=$form['status']===$s?'selected':''?>><?=e($s)?></option><?php endforeach;?></select></label></div>
<label>Shoot date<input name="shoot_date" type="date" value="<?=e($form['shoot_date'])?>"></label>
<div class="field-row"><label>Quoted total ($)<input name="quoted" inputmode="decimal" value="<?=e($error!==''&&is_string($_POST['quoted']??null)?$_POST['quoted']:dollars((int)$form['quoted']))?>"></label><label>Payments received ($)<input name="paid" inputmode="decimal" value="<?=e($error!==''&&is_string($_POST['paid']??null)?$_POST['paid']:dollars((int)$form['paid']))?>"></label></div>
<label>Notes<textarea name="details" maxlength="5000" rows="4" placeholder="Shoot details, locations, deliverables…"><?=e($form['details'])?></textarea></label>
<button type="submit"><?=$edit?'Save changes':'Add project'?></button></form></section>
<section class="panel projects"><div class="panel-head"><div><h2>Projects &amp; leads</h2><p><?=e(count($visible))?> displayed · <?=e(count($active))?> active</p></div></div>
<nav class="filters" aria-label="Project status"><a class="<?=$filter===''?'selected':''?>" href="./">All active</a><?php foreach($statuses as $s):?><a class="<?=$filter===$s?'selected':''?>" href="?status=<?=rawurlencode($s)?>"><?=e($s)?></a><?php endforeach;?></nav>
<?php if(!$visible):?><div class="empty"><div class="empty-icon">+</div><strong>No projects in this view</strong><p>Add your first project using the form.</p></div><?php else:?><div class="table-wrap"><table><thead><tr><th>Client / project</th><th>Service</th><th>Status</th><th>Shoot date</th><th>Quoted</th><th>Paid</th><th></th></tr></thead><tbody><?php foreach($visible as $r):?><tr><td><strong><?=e($r['name'])?></strong><?php if($r['email']!==''):?><small><?=e($r['email'])?></small><?php endif;?></td><td><?=e($r['service'])?></td><td><span class="state"><?=e($r['status'])?></span></td><td><?=e($r['shoot_date']?:'—')?></td><td><?=e(cash((int)$r['quoted']))?></td><td><?=e(cash((int)$r['paid']))?></td><td><a href="?edit=<?=e($r['id'])?>#project-form">Edit</a></td></tr><?php endforeach;?></tbody></table></div><?php endif;?></section>
</div>
<footer>PHANTOM 3D VIEWS <span>•</span> Private business dashboard <span>•</span> Payment amounts are manually recorded, not linked to Stripe.</footer>
</main></body></html>
