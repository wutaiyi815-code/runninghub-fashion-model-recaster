"""Identity-only batch bookkeeping. Creative descriptions are authored after visual inspection."""
from pathlib import Path
from collections import Counter
from decimal import Decimal
import argparse, datetime as dt, hashlib, html, json, re, shutil, time, uuid
from PIL import Image, ImageOps, ImageDraw

MODEL='GPT Image 2.5 Sunburst Official'
ENDPOINT='rhart-image-g-2.5-official-token/sunburst/edit'
PARAMS={'aspectRatio':'3:4','resolution':'2k','quality':'max','background':'auto','outputFormat':'png'}
EXTENSIONS={'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff'}
STYLES={'可爱灵动':'a cute and lightly spirited fashion presence',
 '帅气利落':'a handsome, crisp and self-possessed fashion presence',
 '美丽优雅':'a beautiful, refined and elegant fashion presence',
 '感性迷人':'a softly sensual and magnetic fashion presence',
 '沉静时尚':'a calm, composed editorial-fashion presence',
 '自然亲切':'a natural, approachable and warmly relatable fashion presence'}
TAIL=('Change only facial identity, hair and the exposed skin appearance needed to match the new complexion. '
 'Match the new face, neck, shoulders, chest, abdomen, arms, hands, fingers and all visible legs to one natural coherent skin tone and compatible skin texture, preserving the original highlights, cast shadows and contact shadows. '
 'Create a genuinely different recognizable person rather than merely smoothing, beautifying or de-aging the original face. '
 'Retain visible pores, fine skin texture and subtle natural asymmetry; avoid plastic skin or a repeated generic beauty template. Professional photorealistic fashion photography.')
HAIR_PATTERNS=[r'\bafro\b',r'爆炸头',r'(?:round\w*|spheri\w*|halo|cloud|ball)[\s-]+(?:\w+[\s-]+){0,3}puff',
 r'(?:puff|voluminous).*?(?:round|sphere|cloud|halo)',r'(?:short|compact|sculpted|oval crown).*?(?:dense|fine|tight)[\s-]+(?:\w+[\s-]+){0,3}coils',
 r'(?:dense|fine|tight)[\s-]+coils.*?(?:short|rounded|oval crown)',r'圆顶.*(?:短卷|紧卷|细卷)',r'球状|云团状']

def now():return dt.datetime.now().astimezone().isoformat()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    for n in range(8):
        try:tmp.replace(p);return
        except PermissionError:
            if n==7:raise
            time.sleep(.15*(n+1))
def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for c in iter(lambda:f.read(1024*1024),b''):h.update(c)
    return h.hexdigest()
def mirror_path(batch):
    v=read(Path(batch)/'manifest.json').get('mirror_batch');return Path(v) if v else None
def sync_file(batch,relative):
    other=mirror_path(batch)
    if other:
        out=other/relative;out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(Path(batch)/relative,out)
def save_job(batch,job):
    relative=Path('jobs')/(job['job_id']+'.json');write(Path(batch)/relative,job)
    try:sync_file(batch,relative)
    except OSError:pass  # Authoritative local checkpoint survives a share outage.
def load_jobs(batch):return [read(Path(batch)/'jobs'/(x+'.json')) for x in read(Path(batch)/'plan.json')['jobs']]
def normalized(p):
    with Image.open(p) as im:im.load();return ImageOps.exif_transpose(im).convert('RGBA')

def init_batch(a):
    target=Path(a.target).resolve();batch=Path(a.batch).resolve()
    if not target.is_dir() or a.count<1:raise ValueError('Valid directory and positive count required')
    if a.aspect_ratio not in {'1:1','1:2','2:1','1:3','3:1','2:3','3:2','3:4','4:3','4:5','5:4','9:16','21:9','9:21','16:9'}:raise ValueError('Unsupported Sunburst aspect ratio')
    files=sorted(p for p in target.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)
    if not files:raise ValueError('No root-level source images')
    if batch.exists():raise ValueError('Use a new batch path, or recover the existing batch')
    mirror=(Path(a.mirror_root).resolve()/batch.name) if a.mirror_root else None
    if mirror and (mirror==batch or mirror.exists()):raise ValueError('Mirror batch must be new and distinct')
    batch.mkdir(parents=True);sources=[]
    for n,p in enumerate(files,1):
        sid=f's{n:04d}';snapshot=batch/'sources'/(sid+'_'+p.name);snapshot.parent.mkdir(exist_ok=True)
        with Image.open(p) as im:im.verify()
        shutil.copy2(p,snapshot);pixels=normalized(snapshot)
        api=batch/'process'/'api_inputs'/(sid+'.png');api.parent.mkdir(parents=True,exist_ok=True);pixels.save(api)
        with Image.open(api) as check:
            if check.size!=pixels.size or check.convert('RGBA').tobytes()!=pixels.tobytes():raise ValueError('PNG pixel mismatch')
        asset=batch/'assets'/(sid+'.jpg');asset.parent.mkdir(exist_ok=True)
        ImageOps.contain(pixels.convert('RGB'),(800,1100)).save(asset,quality=95)
        sources.append({'source_id':sid,'original':str(p),'relative':p.name,'snapshot':str(snapshot),
            'sha256':digest(snapshot),'dimensions':list(pixels.size),'api_input':str(api),'api_input_pixel_equivalent':True})
    m={'version':1,'batch_id':batch.name,'target':str(target),'count':a.count,'model':MODEL,'endpoint':ENDPOINT,
       'parameters':{**PARAMS,'aspectRatio':a.aspect_ratio,'resolution':a.resolution,'quality':a.quality},
       'sources':sources,'scope':'root images only','created_at':now(),'mirror_batch':str(mirror) if mirror else None}
    write(batch/'manifest.json',m);write(batch/'.model_recast_batch.json',{'skill':'runninghub-fashion-model-recaster'})
    for start in range(0,len(sources),6):
        group=sources[start:start+6];canvas=Image.new('RGB',(1200,600*((len(group)+2)//3)),'#eeeeea');draw=ImageDraw.Draw(canvas)
        for k,s in enumerate(group):
            x=k%3*400;y=k//3*600;draw.text((x+8,y+8),s['source_id'],fill='black')
            with Image.open(batch/'assets'/(s['source_id']+'.jpg')) as im:t=ImageOps.contain(im,(390,560))
            canvas.paste(t,(x+(400-t.width)//2,y+30+(560-t.height)//2))
        canvas.save(batch/f'contact_{start//6+1:02d}.jpg',quality=94)
    if mirror:
        mirror.mkdir(parents=True)
        for name in ['manifest.json','.model_recast_batch.json']:shutil.copy2(batch/name,mirror/name)
        for name in ['sources','assets']:shutil.copytree(batch/name,mirror/name)
    return {'batch':str(batch),'sources':len(sources),'expected':len(sources)*a.count}

def clean(s):return ' '.join(s.lower().split())
def validate_designs(m,designs):
    expected={(s['source_id'],v) for s in m['sources'] for v in range(1,m['count']+1)}
    keys=[(d['source_id'],d['variant']) for d in designs]
    if len(keys)!=len(set(keys)) or set(keys)!=expected:raise ValueError('Cover every source x variant exactly once')
    mapping={};signatures=set();hair={}
    for d in designs:
        if d['pose_mode']!='original':raise ValueError('All variants must preserve original pose')
        if d['primary_style'] not in STYLES:raise ValueError('Choose one of six primary styles')
        if not d.get('preservation_notes','').strip() or not d.get('title_cn','').strip():raise ValueError('Source-specific observations and title required')
        people=d.get('people_count');subjects=d.get('subjects')
        if type(people)!=int or not subjects or people<len(subjects):raise ValueError('Invalid people count / subject mapping')
        roles=[]
        for s in subjects:
            if s['gender'] not in ('female','male') or type(s['age'])!=int or not 19<=s['age']<=22:raise ValueError('Explicit gender presentation and adult age 19-22 required')
            for field in ['role','ethnicity','facial_features','hairstyle']:
                if not isinstance(s.get(field),str) or not s[field].strip():raise ValueError('Missing '+field)
                if re.search(r'[\u3400-\u9fff]',s[field]):raise ValueError('Creative fields must be English: '+field)
            if any(re.search(p,s['hairstyle'],re.I) for p in HAIR_PATTERNS):raise ValueError('Prohibited afro/puffed/fine-coil hairstyle: '+s['hairstyle'])
            pair=(clean(s['facial_features']),clean(s['hairstyle']))
            if pair in signatures:raise ValueError('Repeated face/hair combination across batch')
            signatures.add(pair);hk=(d['source_id'],s['role']);hv=clean(s['hairstyle'])
            if hv in hair.setdefault(hk,set()):raise ValueError('Same hairstyle repeated within source')
            hair[hk].add(hv);roles.append((s['role'],s['gender']))
        if len(roles)!=len(set(r for r,g in roles)):raise ValueError('Subject roles must be unique')
        signature=(people,tuple(roles));sid=d['source_id']
        if sid in mapping and mapping[sid]!=signature:raise ValueError('People / roles / presentation changed between variants')
        mapping[sid]=signature
        if re.search(r'[\u3400-\u9fff]',d['preservation_notes']):raise ValueError('Preservation notes must be English')
    return True

def render(d):
    parts=[]
    for s in d['subjects']:
        word='woman' if s['gender']=='female' else 'man'
        parts.append(f"Recast the {s['gender']} {s['role']} as a newly invented fictional {s['ethnicity']} {word}, age {s['age']}, a strikingly attractive young adult fashion model with a natural, distinctive identity and {STYLES[d['primary_style']]}. Facial features and complexion: {s['facial_features'].rstrip('.')}. Hairstyle: {s['hairstyle'].rstrip('.')}.")
    first=' '.join(parts)+' Convey this single primary character through coordinated facial features, hair and overall presence, preserving the original expression without adding a smile, exaggerated emotion or a new gesture.'
    second=(f"Preserve the original {d['people_count']} people and each person's gender presentation. Preserve the clothing, garment fit, fabric, colors, patterns, wearing method, accessories, handheld objects, body proportions and silhouette, head-to-body size, pose, hand and finger gestures, head orientation, gaze, subject positions, shot size, composition, camera position, background and lighting. Keep background people unchanged. "+d['preservation_notes'].strip()+' Do not use afro, rounded puff or dense short fine-coil hairstyles. Output one edited photograph only, without added text or a collage.')
    return first+'\n\n'+second+'\n\n'+TAIL

def plan_batch(a):
    batch=Path(a.batch);m=read(batch/'manifest.json');designs=read(a.designs)
    if (batch/'plan.json').exists() or (batch/'jobs').exists():raise ValueError('Existing plan/jobs must be recovered, not overwritten')
    validate_designs(m,designs);sources={s['source_id']:s for s in m['sources']};ids=[];full=[];overview=[]
    for d in sorted(designs,key=lambda x:(x['source_id'],x['variant'])):
        s=sources[d['source_id']];jid=f"{d['source_id']}_v{d['variant']:03d}";prompt=render(d)
        if not 2<=len(prompt)<=32000:raise ValueError('Prompt length out of range')
        j={'job_id':jid,'source_id':d['source_id'],'variant':d['variant'],'design':d,'title_cn':d['title_cn'],
            'primary_style':d['primary_style'],'source':s['snapshot'],'original':s['original'],'source_sha256':s['sha256'],
            'api_input':s['api_input'],'prompt':prompt,'planned_parameters':m['parameters'],'status':'prepared',
            'task_id':None,'output':None,'qc':'not_generated','model':MODEL,'endpoint':ENDPOINT,'corrections':0}
        save_job(batch,j);p=batch/'prompts'/(jid+'_en.txt');p.parent.mkdir(exist_ok=True);p.write_text(prompt,encoding='utf-8');sync_file(batch,p.relative_to(batch))
        ids.append(jid);full.append('## '+jid+' · '+s['relative']+'\n\n'+prompt)
        overview.append({'job_id':jid,'source':s['relative'],'style':d['primary_style'],'title':d['title_cn'],'subjects':d['subjects']})
    write(batch/'designs.json',designs)
    write(batch/'plan.json',{'jobs':ids,'expected':len(ids),'generation_authorized':a.authorize_run,'created_at':now()})
    write(batch/'identity_overview.json',overview)
    (batch/'全部英文提示词.md').write_text('# 模特重新选角 · 实际英文提示词\n\n'+'\n\n'.join(full),encoding='utf-8')
    for name in ['designs.json','plan.json','identity_overview.json','全部英文提示词.md']:sync_file(batch,name)
    return {'planned':len(ids),'generation_authorized':a.authorize_run,'semantic_review':'Agent must confirm distinct identities and allowed hair after visual inspection'}

def qc_job(a):
    batch=Path(a.batch);j=read(batch/'jobs'/(a.job+'.json'))
    if j['status']!='downloaded' or not Path(j.get('output') or '').is_file():raise ValueError('Cannot QC missing output')
    if not a.note.strip():raise ValueError('Actual visual findings required')
    j.update(qc=a.status,qc_note=a.note,qc_reviewed_at=now());save_job(batch,j)
    return {'job':a.job,'qc':a.status}

def gallery(batch):
    batch=Path(batch);m=read(batch/'manifest.json');jobs=load_jobs(batch);sections=[]
    out=batch/'comparisons';out.mkdir(exist_ok=True)
    for s in m['sources']:
        group=[j for j in jobs if j['source_id']==s['source_id']]
        tiles=[('SOURCE',s['snapshot'])]+[(f"V{j['variant']} | {j.get('qc')}",j.get('output')) for j in group]
        cols=min(4,len(tiles));rows=(len(tiles)+cols-1)//cols
        body=Image.new('RGB',(cols*360,rows*530),'#eeeee8');faces=Image.new('RGB',(cols*360,rows*350),'#eeeee8')
        bd=ImageDraw.Draw(body);fd=ImageDraw.Draw(faces)
        for k,(label,path) in enumerate(tiles):
            x=k%cols*360;y=k//cols;bd.text((x+8,y*530+8),label,fill='black');fd.text((x+8,y*350+8),label,fill='black')
            if path and Path(path).is_file():
                with Image.open(path) as im:
                    im=ImageOps.exif_transpose(im).convert('RGB');t=ImageOps.contain(im,(350,490))
                    body.paste(t,(x+(360-t.width)//2,y*530+30+(490-t.height)//2))
                    face=im.crop((int(im.width*.12),0,int(im.width*.88),int(im.height*.38)));t=ImageOps.contain(face,(350,310))
                    faces.paste(t,(x+(360-t.width)//2,y*350+30+(310-t.height)//2))
        for suffix,canvas in [('body',body),('faces',faces)]:
            f=out/(s['source_id']+'_'+suffix+'.jpg');canvas.save(f,quality=94);sync_file(batch,f.relative_to(batch))
        cards=['<article><h3>原图</h3><img src="assets/'+s['source_id']+'.jpg"></article>']
        for j in group:
            title=html.escape('V'+str(j['variant'])+' · '+j['primary_style']+' · '+j['title_cn'])
            content='<p>'+html.escape(j['status'])+'</p>'
            if j.get('output') and Path(j['output']).is_file():content='<a href="images/'+Path(j['output']).name+'"><img src="images/'+Path(j['output']).name+'"></a>'
            cards.append('<article><h3>'+title+'</h3>'+content+'<p>'+html.escape(j.get('qc','not_generated'))+'</p></article>')
        sections.append('<section><h2>'+html.escape(s['source_id']+' · '+s['relative'])+'</h2><div class="row">'+''.join(cards)+'</div><details><summary>头部对照</summary><img src="comparisons/'+s['source_id']+'_faces.jpg"></details></section>')
    counts=dict(Counter(j['status'] for j in jobs));qcs=dict(Counter(j.get('qc') for j in jobs))
    summary={'expected':len(jobs),'states':counts,'qc':qcs};write(batch/'summary.json',summary);sync_file(batch,'summary.json')
    page='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>模特重新选角</title><style>body{margin:24px;background:#eeeee8;font:16px/1.6 system-ui}section{padding:18px;background:white;margin:24px 0}.row{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}img{width:100%;height:auto}h2{overflow-wrap:anywhere}h3{font-size:16px}@media(max-width:700px){.row{grid-template-columns:repeat(2,1fr)}}</style><h1>原图与独立选角版本</h1><p>'+html.escape(json.dumps(summary,ensure_ascii=False))+'</p>'+''.join(sections)+'</html>'
    (batch/'生成结果对照.html').write_text(page,encoding='utf-8');sync_file(batch,'生成结果对照.html')
    return summary

def verify(batch):
    batch=Path(batch);m=read(batch/'manifest.json');jobs=load_jobs(batch);ids=[];cost=Decimal('0');known=0;issues=[]
    if len(jobs)!=len(m['sources'])*m['count']:issues.append('Incomplete job coverage')
    for s in m['sources']:
        if digest(s['original'])!=s['sha256'] or digest(s['snapshot'])!=s['sha256']:issues.append('Source changed: '+s['source_id'])
    for j in jobs:
        if j.get('task_id'):
            ids.append(j['task_id']);p=batch/'prompts'/(j['job_id']+'_en.txt')
            if j.get('submitted_prompt_sha256')!=hashlib.sha256(p.read_text(encoding='utf-8').encode('utf-8')).hexdigest():issues.append('Prompt mismatch: '+j['job_id'])
            if j.get('submitted_parameters')!=m['parameters']:issues.append('Parameter mismatch: '+j['job_id'])
        if j['status']=='downloaded':
            file=Path(j['output'])
            if not file.is_file() or digest(file)!=j['sha256']:issues.append('Output hash/missing: '+j['job_id']);continue
            with Image.open(file) as im:
                im.load();x,y=map(int,m['parameters']['aspectRatio'].split(':'));threshold={'1k':1024,'2k':2048,'4k':3840}[m['parameters']['resolution']]
                if im.format!='PNG' or im.width*y!=im.height*x or max(im.size)<threshold:issues.append('Output specs: '+j['job_id'])
            if j.get('qc') not in ('approved','needs_review'):issues.append('Visual review missing: '+j['job_id'])
            mirror=mirror_path(batch)
            if mirror and (not (mirror/'images'/file.name).is_file() or digest(mirror/'images'/file.name)!=j['sha256']):issues.append('Mirror mismatch: '+j['job_id'])
        usage=j.get('usage') or {};v=usage.get('consumeMoney')
        if v is None:v=usage.get('thirdPartyConsumeMoney')
        if v is not None:cost+=Decimal(str(v));known+=1
    if len(set(ids))!=len(ids):issues.append('Duplicate task IDs')
    result={'expected':len(jobs),'states':dict(Counter(j['status'] for j in jobs)),'qc':dict(Counter(j.get('qc') for j in jobs)),
        'terminal':all(j['status'] in ('downloaded','failed') for j in jobs),'unique_task_ids':len(set(ids)),
        'reported_cost_sum':str(cost),'tasks_with_non_null_cost':known,'parameters':m['parameters'],'issues':issues,'verified_at':now()}
    write(batch/'verification_report.json',result);sync_file(batch,'verification_report.json');return result

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
    q=sub.add_parser('init');q.add_argument('--target',required=True);q.add_argument('--batch',required=True);q.add_argument('--mirror-root');q.add_argument('--count',type=int,default=3)
    q.add_argument('--aspect-ratio',default='3:4');q.add_argument('--resolution',choices=['1k','2k','4k'],default='2k');q.add_argument('--quality',choices=['auto','low','medium','high','xhigh','max'],default='max')
    q=sub.add_parser('plan');q.add_argument('--batch',required=True);q.add_argument('--designs',required=True);q.add_argument('--authorize-run',action='store_true')
    q=sub.add_parser('qc');q.add_argument('--batch',required=True);q.add_argument('--job',required=True);q.add_argument('--status',choices=['approved','needs_review'],required=True);q.add_argument('--note',required=True)
    for name in ['gallery','verify']:
        q=sub.add_parser(name);q.add_argument('--batch',required=True)
    a=p.parse_args()
    result={'init':lambda:init_batch(a),'plan':lambda:plan_batch(a),'qc':lambda:qc_job(a),'gallery':lambda:gallery(a.batch),'verify':lambda:verify(a.batch)}[a.cmd]()
    print(json.dumps(result,ensure_ascii=False))
    if a.cmd=='verify' and result['issues']:raise SystemExit(1)

if __name__=='__main__':main()
