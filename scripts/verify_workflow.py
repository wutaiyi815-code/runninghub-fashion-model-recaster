"""Offline integration checks with synthetic photos and mocked HTTP; never calls a provider."""
import argparse, contextlib, copy, io, json, os, sys, threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import requests
import batch_workspace as bw
import runninghub_jobs as rh

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args()
    root=Path(a.output).resolve()
    if root.exists():raise ValueError('Use a new offline test output directory')
    root.mkdir(parents=True);passed=[]
    source=root/'source';source.mkdir();(source/'nested').mkdir()
    Image.new('RGBA',(36,48),(47,81,100,163)).save(source/'a.png')
    Image.new('RGB',(40,60),'white').save(source/'nested'/'excluded.jpg')
    def make_batch(name):
        batch=root/name
        bw.init_batch(SimpleNamespace(target=str(source),batch=str(batch),mirror_root=str(root/'share'),count=3,aspect_ratio='3:4',resolution='2k',quality='max'))
        m=bw.read(batch/'manifest.json');assert len(m['sources'])==1
        original=bw.normalized(source/'a.png')
        with Image.open(m['sources'][0]['api_input']) as im:assert im.size==original.size and im.convert('RGBA').tobytes()==original.tobytes()
        faces=['warm olive skin, diamond face, dark almond eyes, straight brows, a long nose and full lower lip',
               'fair freckled skin, round oval face, grey eyes, arched brows, a small nose and bow-shaped lips',
               'deep brown skin, long heart face, wide dark eyes, flat brows, a broad nose and full lips']
        hair=['a low-volume black side-swept smooth crop with a neat nape','long strawberry-blonde loose waves kept behind the shoulders','fine black braids in a chin-length bob']
        ethnicities=['Lebanese Arab','Nordic White','Afro-Caribbean Black']
        designs=[{'source_id':'s0001','variant':n+1,'people_count':1,'pose_mode':'original','primary_style':list(bw.STYLES)[n],
                  'title_cn':'离线测试版本'+str(n+1),'preservation_notes':'Keep the exact original pose, head direction, gaze and both hand gestures.',
                  'subjects':[{'role':'main model','gender':'female','age':19+n,'ethnicity':ethnicities[n],'facial_features':faces[n],'hairstyle':hair[n]}]} for n in range(3)]
        f=root/(name+'_designs.json');bw.write(f,designs)
        bw.plan_batch(SimpleNamespace(batch=str(batch),designs=str(f),authorize_run=True))
        return batch,m,designs
    batch,m,designs=make_batch('normal')
    passed.append('Root-only inputs; originals unchanged; alpha and decoded pixels preserved in PNG')
    prompt=bw.read(batch/'jobs'/'s0001_v003.json')['prompt']
    assert len(prompt.split('\n\n'))==3 and 'Afro-Caribbean Black woman' in prompt and 'Do not use afro' in prompt
    assert prompt.endswith(bw.TAIL)
    passed.append('Three English paragraphs, explicit casting, compact final paragraph')
    def rejected(ds):
        try:bw.validate_designs(m,ds)
        except ValueError:return
        raise AssertionError('Invalid designs accepted')
    for hair in ['a short black sculpted natural afro with dense fine coils, an oval crown and closely tapered sides',
                 'a spherical rounded puff hairstyle','compact rounded fine coils with an oval crown']:
        bad=copy.deepcopy(designs);bad[0]['subjects'][0]['hairstyle']=hair;rejected(bad)
    for age in [18,23]:
        bad=copy.deepcopy(designs);bad[0]['subjects'][0]['age']=age;rejected(bad)
    bad=copy.deepcopy(designs);bad[1]['pose_mode']='continuation';rejected(bad)
    bad=copy.deepcopy(designs);bad[1]['subjects'][0]['gender']='male';rejected(bad)
    rejected(designs[:-1]);bad=copy.deepcopy(designs);bad[1]['subjects'][0]=copy.deepcopy(bad[0]['subjects'][0]);rejected(bad)
    passed.append('Forbidden example and equivalent puff styles rejected; ethnic Afro prefix allowed; ages, coverage, pose and gender checked')
    attempts=[];uploads=[];active=set();maximum=[0];lock=threading.Lock()
    raw=io.BytesIO();Image.new('RGB',(1536,2048),'#888888').save(raw,format='PNG');png=raw.getvalue()
    class Response:
        status_code=200;text='mock'
        def __init__(self,data=None):self.data=data
        def json(self):return self.data
        def raise_for_status(self):return None
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def iter_content(self,*args):yield png
    def fake_post(url,**kw):
        assert url.startswith(rh.BASE+'/')
        if url.endswith('/media/upload/binary'):
            uploads.append(1);return Response({'code':0,'data':{'download_url':'https://offline.invalid/input.png'}})
        if url.endswith('/'+rh.EP):
            with lock:
                task='offline-'+str(len(attempts)+1);attempts.append(kw['json']);active.add(task);maximum[0]=max(maximum[0],len(active))
            return Response({'taskId':task,'status':'QUEUED'})
        assert url.endswith('/query')
        with lock:active.discard(kw['json']['taskId'])
        return Response({'taskId':kw['json']['taskId'],'status':'SUCCESS','results':[{'url':'https://offline.invalid/output.png'}],
                         'usage':{'consumeMoney':None,'thirdPartyConsumeMoney':'0.3'}})
    def run_mock(path,post=fake_post,workers=3):
        rh.configure(path)
        with patch.dict(os.environ,{'RUNNINGHUB_API_KEY':'offline-test-token'}),patch.object(rh.requests,'post',post),patch.object(rh.requests,'get',lambda *a,**k:Response()),patch.object(rh,'POLL_INTERVAL',0),contextlib.redirect_stdout(io.StringIO()):
            with rh.process_lock():rh.run(workers,None)
    run_mock(batch);assert len(attempts)==3 and len(uploads)==1 and maximum[0]<=3
    before=len(attempts);run_mock(batch);assert len(attempts)==before
    for j in bw.load_jobs(batch):bw.qc_job(SimpleNamespace(batch=str(batch),job=j['job_id'],status='approved',note='OFFLINE synthetic fixture only; not a real visual review'))
    bw.gallery(batch);report=bw.verify(batch)
    assert report['terminal'] and not report['issues'] and report['reported_cost_sum']=='0.9'
    passed.append('Mocked upload/submit/query/download, upload reuse, concurrency bound, mirror hashes, gallery, cost fallback and no repeat submission')
    # Do not overwrite an existing plan or original snapshot.
    try:bw.plan_batch(SimpleNamespace(batch=str(batch),designs=str(root/'normal_designs.json'),authorize_run=True))
    except ValueError:pass
    else:raise AssertionError('Existing plan was overwritten')
    assert bw.digest(source/'a.png')==m['sources'][0]['sha256']
    # An accepted task saved before a missing callback is recovered without POST submit.
    recovered,_,_=make_batch('callback_lost');rh.configure(recovered)
    j=bw.read(recovered/'jobs'/'s0001_v001.json');j.update(status='submitting',submit_attempt_id='attempt-one',
        submitted_prompt_sha256=__import__('hashlib').sha256(j['prompt'].encode()).hexdigest(),submitted_parameters=rh.PARAMS)
    rh.persist(j);rh.record_remote(j,{'taskId':'already-accepted','status':'RUNNING'},'submit')
    before=len(attempts);run_mock(recovered)
    assert len(attempts)==before+2 and bw.read(recovered/'jobs'/'s0001_v001.json')['task_id']=='already-accepted'
    passed.append('Saved accepted response recovered without resubmitting that job')
    uncertain,_,_=make_batch('uncertain');rh.configure(uncertain)
    j=bw.read(uncertain/'jobs'/'s0001_v001.json');j.update(status='submission_uncertain',submit_attempt_id='missing');rh.persist(j)
    before=len(attempts);run_mock(uncertain);assert len(attempts)==before
    passed.append('Unknown submission result blocks fresh paid submissions')
    balance,_,_=make_batch('balance');before=len(attempts)
    def insufficient(url,**kw):
        if url.endswith('/'+rh.EP):return Response({'taskId':'','status':'','errorCode':'605','errorMessage':'Insufficient balance'})
        return fake_post(url,**kw)
    run_mock(balance,insufficient,1);js=bw.load_jobs(balance)
    assert sum(j['status']=='submit_rejected' for j in js)==1 and len(attempts)==before
    rh.configure(balance)
    with contextlib.redirect_stdout(io.StringIO()):assert rh.resume_rejected('605')==1
    assert all(not j.get('task_id') for j in bw.load_jobs(balance))
    passed.append('605 stops fresh submissions; explicit reset touches only unaccepted rejection')
    rh.configure(batch)
    with rh.process_lock():
        try:
            with rh.process_lock():raise AssertionError('Second monitor acquired batch lock')
        except RuntimeError:pass
    passed.append('Concurrent monitor rejected by OS-held batch lock')
    # Every HTTP function was mocked during run; check no dummy token reached artifacts.
    for f in root.rglob('*.json'):assert 'offline-test-token' not in f.read_text(encoding='utf-8')
    result={'status':'passed','checks':passed,'real_provider_calls':0,'artifacts':str(root)}
    bw.write(root/'test_report.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
