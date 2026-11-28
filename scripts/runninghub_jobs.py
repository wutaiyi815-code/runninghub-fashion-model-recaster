"""Task-scoped resumable RunningHub adapter. Credentials are environment-only."""
from __future__ import annotations
import argparse, concurrent.futures, datetime as dt, hashlib
import json, os, shutil, threading, time, uuid
from pathlib import Path
import requests
from PIL import Image

LOCAL=REMOTE=None
M={}
PARAMS={}
EP='rhart-image-g-2.5-official-token/sunburst/edit'
BASE='https://www.runninghub.ai/openapi/v2'
LOCK=threading.RLock()
STOP=threading.Event()
UPLOAD_LOCKS={}
KEY=''
POLL_INTERVAL=12

def configure(batch):
    global LOCAL,REMOTE,M,PARAMS,UPLOAD_LOCKS
    LOCAL=Path(batch).resolve();M=read(LOCAL/'manifest.json')
    REMOTE=Path(M.get('mirror_batch') or LOCAL);PARAMS=M['parameters']
    UPLOAD_LOCKS={s['source_id']:threading.Lock() for s in M['sources']}
    STOP.clear()

def now():return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat()
def read(p):
    for attempt in range(8):
        try:return json.loads(Path(p).read_text(encoding='utf-8'))
        except (PermissionError,FileNotFoundError):
            if attempt==7:raise
            time.sleep(.2*(attempt+1))
def write(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    for attempt in range(8):
        try:tmp.replace(p);break
        except PermissionError:
            if attempt==7:raise
            time.sleep(min(.2*(attempt+1),1.2))
def persist(j):
    with LOCK:
        write(LOCAL/'jobs'/(j['job_id']+'.json'),j)
        try:write(REMOTE/'jobs'/(j['job_id']+'.json'),j)
        except OSError as error:
            j['shared_metadata_sync_pending']=True
            write(LOCAL/'jobs'/(j['job_id']+'.json'),j)
            event('shared_metadata_sync_pending',job=j['job_id'],error=safe_error(error))
def event(kind,**data):
    with LOCK:
        record={'time':now(),'event':kind,**data}
        with (LOCAL/'generation_events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')
        print(json.dumps(record,ensure_ascii=False),flush=True)
def safe_error(e):
    msg=str(e).replace(KEY,'<REDACTED>') if KEY else str(e)
    # URLs can carry temporary access tokens; do not put them into terminal logs.
    import re
    return re.sub(r'https?://\S+','<URL>',msg)[:1200]
def headers():return {'Authorization':'Bearer '+KEY}
def post(path,body):
    r=requests.post(BASE+'/'+path.lstrip('/'),json=body,headers=headers(),timeout=(10,40))
    try:data=r.json()
    except ValueError:data={'errorMessage':r.text[:1000]}
    return r.status_code,data
def get_upload(j):
    sid=j['source_id']
    with UPLOAD_LOCKS[sid]:
        cache=read(LOCAL/'uploads.json') if (LOCAL/'uploads.json').exists() else {}
        if sid in cache and time.time()-cache[sid]['created_epoch']<20*3600:return cache[sid]['url']
        with Path(j['api_input']).open('rb') as f:
            r=requests.post(BASE+'/media/upload/binary',headers=headers(),files={'file':(Path(j['api_input']).name,f,'image/png')},timeout=(10,40))
        data=r.json()
        if r.status_code!=200 or data.get('code',0)!=0:raise RuntimeError('UPLOAD_HTTP_'+str(r.status_code)+' '+str(data.get('message',data.get('msg',''))))
        url=(data.get('data') or {}).get('download_url')
        if not url:raise RuntimeError('UPLOAD_RESPONSE_MISSING_URL')
        with LOCK:
            cache=read(LOCAL/'uploads.json') if (LOCAL/'uploads.json').exists() else {}
            cache[sid]={'url':url,'created_epoch':time.time(),'created_at':now(),'source_sha256':j['source_sha256']}
            write(LOCAL/'uploads.json',cache)
        event('source_uploaded',source_id=sid)
        return url
def record_remote(j,data,stage):
    # Raw result URLs are checkpointed only in the task's transient recovery files.
    write(LOCAL/'process'/'remote_responses'/(j['job_id']+'_'+stage+'.json'),{**data,'_local_attempt_id':j.get('submit_attempt_id')})
def download(j,data):
    result=(data.get('results') or [None])[0]
    url=(result or {}).get('url')
    if not url:raise RuntimeError('SUCCESS_WITHOUT_RESULT_URL')
    folder=LOCAL/'images';folder.mkdir(exist_ok=True)
    tmp=folder/(j['job_id']+'.incoming')
    with requests.get(url,stream=True,timeout=(10,40)) as r:
        r.raise_for_status()
        with tmp.open('wb') as f:
            for part in r.iter_content(1024*1024):f.write(part)
    with Image.open(tmp) as im:
        im.load();size=list(im.size);fmt=im.format
    suffix={'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}.get(fmt)
    if not suffix:raise RuntimeError('UNEXPECTED_IMAGE_FORMAT_'+str(fmt))
    dest=folder/(j['job_id']+suffix);tmp.replace(dest)
    shared=REMOTE/'images'/dest.name
    if shared!=dest:
        try:shared.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,shared)
        except OSError as error:event('shared_output_sync_pending',job=j['job_id'],error=safe_error(error))
    j.update(status='downloaded',output=str(dest),shared_output=str(shared),local_output=str(dest),dimensions=size,
        output_format=fmt,sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),downloaded_at=now(),
        specification_check={'aspect_ratio':size[0]*int(PARAMS['aspectRatio'].split(':')[1])==size[1]*int(PARAMS['aspectRatio'].split(':')[0]),
            'resolution':max(size)>={'1k':1024,'2k':2048,'4k':3840}[PARAMS['resolution']],'png':fmt=='PNG'},qc='pending')
    persist(j)
    event('downloaded',job=j['job_id'],size=size,format=fmt)

def worker(j):
    try:
        if j.get('output') and Path(j['output']).exists():return
        if not j.get('task_id'):
            if j['status'] not in ('approved','prepared'):return
            if STOP.is_set():return
            url=get_upload(j)
            if STOP.is_set():return
            j.update(status='submitting',submission_started_at=now(),submit_attempt_id=uuid.uuid4().hex);persist(j)
            payload={'prompt':j['prompt'],'imageUrls':[url],**PARAMS}
            # Persist a payload digest, never image data, image URL or credentials.
            j['submitted_prompt_sha256']=hashlib.sha256(j['prompt'].encode('utf-8')).hexdigest()
            j['submitted_parameters']=PARAMS.copy();persist(j)
            http,data=post(EP,payload)
            record_remote(j,data,'submit')
            task=data.get('taskId')
            if not task:
                explicit=str(data.get('errorCode')) in ('605','1007') or http in (400,401,403,422,429)
                j.update(status='submit_rejected' if explicit else 'submission_uncertain',http_status=http,
                    last_error_code=str(data.get('errorCode') or ''),error=safe_error(json.dumps(data,ensure_ascii=False)))
                persist(j);STOP.set();event('submit_rejected',job=j['job_id'],http=http,error=j['error']);return
            j.update(task_id=str(task),generation_submitted=True,submitted_at=now(),provider_status=data.get('status','UNKNOWN'),status='remote_running')
            persist(j);event('submitted',job=j['job_id'],task_id=str(task),provider_status=j['provider_status'])
        failures=0;started=time.monotonic()
        while time.monotonic()-started<2400:
            if j.get('provider_status')=='SUCCESS':
                data=read(LOCAL/'process'/'remote_responses'/(j['job_id']+'_success.json'))
                download(j,data);return
            time.sleep(POLL_INTERVAL)
            try:
                http,data=post('/query',{'taskId':j['task_id']})
                if http!=200 or not data.get('status'):raise RuntimeError('QUERY_HTTP_'+str(http)+' '+json.dumps(data,ensure_ascii=False))
            except Exception as e:
                failures+=1;j.update(last_query_error=safe_error(e),query_failures=failures,last_query_at=now());persist(j)
                event('query_error',job=j['job_id'],consecutive=failures,error=j['last_query_error'])
                if failures>=3:
                    j['status']='recovery_required';persist(j);STOP.set();return
                continue
            failures=0;status=data['status'];previous=j.get('provider_status')
            if status=='SUCCESS':record_remote(j,data,'success')
            if status=='FAILED':record_remote(j,data,'failure')
            j.update(provider_status=status,last_query_at=now(),query_failures=0,usage=data.get('usage') or j.get('usage',{}))
            persist(j)
            if previous!=status:event('provider_status',job=j['job_id'],status=status)
            if status=='SUCCESS':
                record_remote(j,data,'success');download(j,data);return
            if status=='FAILED':
                record_remote(j,data,'failure');j.update(status='failed',error=safe_error(data.get('errorMessage') or data.get('failedReason') or data.get('errorCode') or 'Provider failure'))
                persist(j);event('failed',job=j['job_id'],error=j['error']);return
        j['status']='recovery_required';persist(j);STOP.set();event('monitoring_limit',job=j['job_id'])
    except Exception as e:
        # Any missing callback after a submission is ambiguous: never resubmit it.
        j.update(status='recovery_required' if j.get('task_id') else ('submission_uncertain' if j.get('status')=='submitting' else 'pre_submit_error'),error=safe_error(e))
        persist(j);event('worker_error',job=j['job_id'],status=j['status'],error=j['error'])
        if not j.get('task_id'):STOP.set()

def snapshot(running=True):
    with LOCK:jobs=[read(LOCAL/'jobs'/(jid+'.json')) for jid in read(LOCAL/'plan.json')['jobs']]
    counts={s:sum(j['status']==s for j in jobs) for s in sorted({j['status'] for j in jobs})}
    state={'time':now(),'pid':os.getpid(),'process_running':running,'expected':len(jobs),'counts':counts,
        'submitted':sum(bool(j.get('task_id')) for j in jobs),'downloaded':sum(j['status']=='downloaded' for j in jobs),
        'provider_states':dict(__import__('collections').Counter(j.get('provider_status','NOT_SUBMITTED') for j in jobs)),
        'stop_new_submissions':STOP.is_set(),'parameters':PARAMS,
        'last_event':(LOCAL/'generation_events.jsonl').stat().st_mtime if (LOCAL/'generation_events.jsonl').exists() else None}
    write(LOCAL/'runtime_status.json',state)
    return state


def restore_submission_response(j):
    if j.get('task_id') or j['status'] not in ('submitting','submission_uncertain'):return
    p=LOCAL/'process'/'remote_responses'/(j['job_id']+'_submit.json')
    data=read(p) if p.exists() else {}
    if data.get('_local_attempt_id')==j.get('submit_attempt_id') and data.get('taskId'):
        j.update(task_id=str(data['taskId']),provider_status=data.get('status','UNKNOWN'),status='remote_running',generation_submitted=True)
        persist(j);event('submission_recovered',job=j['job_id'],task_id=j['task_id'])
    else:
        STOP.set();event('ambiguous_submission_requires_audit',job=j['job_id'])

def run(workers,selected):
    global KEY
    KEY=os.environ.pop('RUNNINGHUB_API_KEY','')
    if not KEY:raise RuntimeError('RUNNINGHUB_API_KEY missing')
    if not 1<=workers<=5:raise ValueError('Use 1-5 workers')
    plan=read(LOCAL/'plan.json')
    if not plan.get('generation_authorized'):raise RuntimeError('Plan has no recorded user generation authorization')
    all_jobs=[read(LOCAL/'jobs'/(jid+'.json')) for jid in plan['jobs']]
    from batch_workspace import digest,validate_designs
    validate_designs(M,[j['design'] for j in all_jobs])
    for s in M['sources']:
        if digest(s['original'])!=s['sha256'] or digest(s['snapshot'])!=s['sha256']:raise ValueError('Source changed: '+s['source_id'])
    for j in all_jobs:
        if not j.get('task_id') and j['status'] in ('prepared','approved'):
            prompt=(LOCAL/'prompts'/(j['job_id']+'_en.txt')).read_text(encoding='utf-8')
            if prompt!=j['prompt']:raise ValueError('Prompt/job mismatch: '+j['job_id'])
    for j in all_jobs:restore_submission_response(j)
    unfinished_remote=[j for j in all_jobs if j.get('task_id') and j['status'] not in ('downloaded','failed')]
    if selected and any(j['job_id'] not in selected for j in unfinished_remote):raise ValueError('Recover all unfinished remote tasks before selecting new jobs')
    if len(unfinished_remote)>workers:raise ValueError('Worker count is below existing in-flight tasks; do not start another submitter')
    jobs=[j for j in all_jobs if not selected or j['job_id'] in selected]
    pending=[j for j in jobs if j['status']!='failed' and not (j.get('output') and Path(j['output']).exists())
        and (j.get('task_id') or j['status'] in ('approved','prepared'))]
    pending.sort(key=lambda j:(not bool(j.get('task_id')),j['job_id']))
    write(LOCAL/'process'/'runtime_handles.json',{'pid':os.getpid(),'workers':workers,'expected':len(all_jobs),
        'status_file':str(LOCAL/'runtime_status.json'),'events_file':str(LOCAL/'generation_events.jsonl'),
        'output_directory':str(LOCAL/'images'),'started_at':now()})
    event('runner_started',pid=os.getpid(),workers=workers,eligible=len(pending))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        active={};iterator=iter(pending)
        def fill():
            while len(active)<workers:
                j=next(iterator,None)
                if j is None:break
                if STOP.is_set() and not j.get('task_id'):continue
                active[pool.submit(worker,j)]=j['job_id']
        fill();last=0
        while active:
            done,_=concurrent.futures.wait(active,timeout=5,return_when=concurrent.futures.FIRST_COMPLETED)
            for f in done:active.pop(f);f.result()
            fill();state=snapshot()
            if time.monotonic()-last>=30:event('heartbeat',counts=state['counts'],submitted=state['submitted'],downloaded=state['downloaded']);last=time.monotonic()
    state=snapshot(False);event('runner_finished',counts=state['counts'],submitted=state['submitted'],downloaded=state['downloaded'])
    KEY=''

def resume_rejected(code):
    count=0
    for jid in read(LOCAL/'plan.json')['jobs']:
        j=read(LOCAL/'jobs'/(jid+'.json'))
        if j['status']=='submit_rejected' and not j.get('task_id') and j.get('last_error_code')==code:
            j.setdefault('submission_rejections',[]).append({'error':j.pop('error',None),'error_code':code,'reset_at':now()})
            j['status']='prepared';persist(j);count+=1
    event('explicit_rejections_reset',code=code,count=count)
    return count

from contextlib import contextmanager
@contextmanager
def process_lock():
    p=LOCAL/'process'/'runner.lock';p.parent.mkdir(parents=True,exist_ok=True)
    f=p.open('a+b')
    if f.tell()==0:f.write(b'0');f.flush()
    f.seek(0)
    try:
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        f.close();raise RuntimeError('Another monitor owns this batch; inspect its recorded PID and command line')
    try:yield
    finally:
        if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
        f.close()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['run','status','resume-rejected']);parser.add_argument('--batch',required=True)
    parser.add_argument('--workers',type=int,default=5);parser.add_argument('--jobs',nargs='*');parser.add_argument('--code')
    args=parser.parse_args()
    configure(args.batch)
    if args.mode=='status':
        p=LOCAL/'runtime_status.json'
        state=read(p) if p.exists() else {'counts':dict(__import__('collections').Counter(read(LOCAL/'jobs'/(j+'.json'))['status'] for j in read(LOCAL/'plan.json')['jobs']))}
        print(json.dumps(state,ensure_ascii=False));return
    with process_lock():
        if args.mode=='resume-rejected':
            if not args.code:raise ValueError('--code is required')
            print(json.dumps({'reset':resume_rejected(args.code)}));return
        try:run(args.workers,args.jobs)
        except Exception as error:
            write(LOCAL/'runner_fatal.json',{'time':now(),'error':safe_error(error),'pid':os.getpid()})
            raise
        finally:
            global KEY
            KEY=''

if __name__=='__main__':main()
