import os, json, sqlite3, uuid, difflib
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Any
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from dotenv import load_dotenv
try:
 from anthropic import Anthropic
except ImportError: Anthropic=None
load_dotenv()
DB=os.getenv('SCOPE_DB','data/scope.db'); Path(DB).parent.mkdir(parents=True,exist_ok=True)
KB=os.getenv('KNOWLEDGE_API_URL','http://localhost:8001'); KEY=os.getenv('ANTHROPIC_API_KEY',''); MODEL=os.getenv('CLAUDE_MODEL','claude-sonnet-4-5')
def conn():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def init():
 with conn() as c: c.executescript('''CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT,baseline_json TEXT,latest_json TEXT,approved INTEGER DEFAULT 0,created_at TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS meeting_runs(id TEXT PRIMARY KEY,project_id TEXT,transcript_name TEXT,transcript TEXT,result_json TEXT,status TEXT DEFAULT 'draft',created_at TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY,project_id TEXT,run_id TEXT,reviewer TEXT,approved_json TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);''')
@asynccontextmanager
async def lifespan(app:FastAPI):
 init(); yield
app=FastAPI(title='AI Tech Consultant — Meeting to Scope',version='1.0.0',lifespan=lifespan)
class ProjectIn(BaseModel): name:str=Field(min_length=2,max_length=150)
class MeetingIn(BaseModel): project_id:str|None=None; project_name:str='New client project'; transcript_name:str='meeting.txt'; transcript:str=Field(min_length=30,max_length=300000)
class ApprovalIn(BaseModel): reviewer:str=Field(min_length=2); approved:bool; notes:str=''

def chunks(text:str,size:int=9000): return [text[i:i+size] for i in range(0,len(text),size)]
async def knowledge_check(q:str):
 try:
  async with httpx.AsyncClient(timeout=15) as client:
   r=await client.post(f'{KB}/ask',json={'question':q}); r.raise_for_status(); return r.json()
 except Exception as e: return {'answer':'Knowledge Brain unavailable; feasibility must remain unverified.','citations':[],'error':type(e).__name__}

def extract(transcript:str):
 # Staged transcript handling: process bounded chunks and preserve source offsets.
 found=[]
 for ci,chunk in enumerate(chunks(transcript)):
  offset=ci*9000
  cursor=0
  for line_no,line in enumerate(chunk.splitlines(keepends=True),1):
   t=line.strip(); line_offset=cursor; cursor+=len(line)
   if len(t)<12: continue
   low=t.lower()
   if any(k in low for k in ['we need','we want','would like','must have','should be able','please add','also need','instead of','change','remove','mobile','search','booking','payment','member']):
    found.append({'text':t,'source':{'chunk':ci+1,'line_in_chunk':line_no,'character_offset':offset+line_offset}})
 # If transcript format is conversational without keywords, retain representative lines as questions.
 if not found:
  lines=[x.strip() for x in transcript.splitlines() if len(x.strip())>20]
  found=[{'text':x,'source':{'chunk':1,'line_in_chunk':i+1,'character_offset':0}} for i,x in enumerate(lines[:12])]
 return found

def claude_extract(transcript:str):
 if not KEY or Anthropic is None: return None
 client=Anthropic(api_key=KEY); results=[]
 for ci,part in enumerate(chunks(transcript)):
  try:
   msg=client.messages.create(model=MODEL,max_tokens=1800,system="Extract explicit client requirements and decisions from this meeting segment. Return only valid JSON array. Each item: {\"text\": string, \"source\": {\"chunk\": integer, \"line_in_chunk\": integer, \"character_offset\": integer}}. Do not invent requirements. Include questions or unresolved items only when clearly stated.",messages=[{"role":"user","content":f"Chunk {ci+1}, character offset {ci*9000}. Preserve line numbers.\n{part}"}])
   raw=''.join(b.text for b in msg.content if getattr(b,'type',None)=='text').strip()
   raw=raw.removeprefix('```json').removesuffix('```').strip()
   data=json.loads(raw)
   for item in data:
    item.setdefault('source',{}); item['source'].setdefault('chunk',ci+1)
    text_value=str(item.get('text','')); pos=part.lower().find(text_value[:80].lower()) if text_value else -1
    if pos>=0:
     item['source']['line_in_chunk']=part.count('\n',0,pos)+1
     item['source']['character_offset']=ci*9000+pos
     item['source']['exact_text_match']=True
    else:
     item['source'].setdefault('line_in_chunk',1); item['source'].setdefault('character_offset',ci*9000); item['source']['exact_text_match']=False
    results.append(item)
  except Exception: continue
 return results or None

def estimate(reqs:list[dict[str,Any]]):
 tasks=[]
 for i,r in enumerate(reqs,1):
  txt=r['text']; low=txt.lower()
  if any(x in low for x in ['setting','configure','enable','change the colour','change colours']): lowh,highh=1,3
  elif any(x in low for x in ['integration','booking','payment','search','mobile','custom','api']): lowh,highh=8,20
  else: lowh,highh=3,8
  tasks.append({'task_id':f'T{i:02d}','description':txt,'estimate_hours':{'low':lowh,'high':highh},'assumptions':['Estimate is preliminary and requires developer review.'],'source':r['source']})
 return tasks

def claude_plan(project_name:str, requirements:list[dict[str,Any]], checks:list[dict[str,Any]]):
 if not KEY or Anthropic is None: return None
 try:
  client=Anthropic(api_key=KEY)
  prompt={"project":project_name,"requirements":requirements,"knowledge_checks":checks}
  msg=client.messages.create(model=MODEL,max_tokens=2600,system="You are the estimation and proposal agent in a software consultancy. Use only the supplied requirements and knowledge-check results. Do not invent features or fixed delivery dates. Return only JSON with keys tasks (array of {task_id,description,estimate_hours:{low,high},assumptions,source}), proposal (string), assumptions (array), unresolved_questions (array). Estimates must be hour ranges and include developer review assumptions. Preserve source objects from requirements.",messages=[{"role":"user","content":json.dumps(prompt)}])
  raw=''.join(b.text for b in msg.content if getattr(b,'type',None)=='text').strip().removeprefix('```json').removesuffix('```').strip()
  data=json.loads(raw)
  if not isinstance(data.get('tasks'),list) or not isinstance(data.get('proposal'),str): return None
  for task in data['tasks']:
   hours=task.get('estimate_hours',{})
   if not isinstance(hours.get('low'),(int,float)) or not isinstance(hours.get('high'),(int,float)) or hours['low']>hours['high']: return None
  return data
 except Exception: return None

@app.get('/health')
def health(): return {'status':'ok','service':'meeting-to-scope'}
@app.post('/projects')
def create_project(p:ProjectIn):
 pid=str(uuid.uuid4())
 with conn() as c:c.execute('INSERT INTO projects(id,name,baseline_json,latest_json,approved) VALUES(?,?,?, ?,0)',(pid,p.name,json.dumps({'requirements':[],'tasks':[]}),json.dumps({'requirements':[],'tasks':[]})))
 return {'project_id':pid,'name':p.name}
@app.post('/meetings/process')
async def process(m:MeetingIn):
 pid=m.project_id
 if pid:
  with conn() as c:
   p=c.execute('SELECT * FROM projects WHERE id=?',(pid,)).fetchone()
  if not p: raise HTTPException(404,'Project not found')
 else: pid=create_project(ProjectIn(name=m.project_name))['project_id']
 requirements=claude_extract(m.transcript) or extract(m.transcript)
 # Consultant/feasibility agent calls Task 1 API for the extracted requirements.
 checks=[]
 for req in requirements:
  checks.append({'requirement':req['text'],'knowledge':await knowledge_check(req['text'])})
 tasks=estimate(requirements)
 plan=claude_plan(m.project_name,requirements,checks)
 if plan:
  tasks=plan['tasks']
 with conn() as c:
  result={'requirements':requirements,'feasibility_checks':checks,'tasks':tasks,'total_hours':{'low':sum(t['estimate_hours']['low'] for t in tasks),'high':sum(t['estimate_hours']['high'] for t in tasks)},'proposal':(plan or {}).get('proposal',f"Proposal for {m.project_name}: deliver the agreed requirements listed below. Work will be scheduled after scope, assumptions, and estimates are approved."),'assumptions':(plan or {}).get('assumptions',['All estimates are indicative ranges, not fixed quotes.','Product settings should be preferred over custom development when verified by the Knowledge Brain.']),'unresolved_questions':(plan or {}).get('unresolved_questions',['Confirm user roles, acceptance criteria, integrations, and launch date.']),'approval_required':True}
  rid=str(uuid.uuid4()); c.execute('INSERT INTO meeting_runs(id,project_id,transcript_name,transcript,result_json) VALUES(?,?,?,?,?)',(rid,pid,m.transcript_name,m.transcript,json.dumps(result))); c.execute('UPDATE projects SET latest_json=? WHERE id=?',(json.dumps(result),pid))
 return {'project_id':pid,'run_id':rid,'result':result}
@app.get('/projects/{pid}')
def get_project(pid:str):
 with conn() as c:
  p=c.execute('SELECT * FROM projects WHERE id=?',(pid,)).fetchone()
  if not p: raise HTTPException(404,'Project not found')
  runs=c.execute('SELECT id,transcript_name,status,created_at FROM meeting_runs WHERE project_id=? ORDER BY created_at',(pid,)).fetchall()
  return {'project':dict(p),'runs':[dict(r) for r in runs]}
@app.get('/projects/{pid}/diff')
def diff(pid:str):
 with conn() as c:
  p=c.execute('SELECT baseline_json,latest_json FROM projects WHERE id=?',(pid,)).fetchone()
  if not p: raise HTTPException(404,'Project not found')
  base=json.loads(p['baseline_json']); latest=json.loads(p['latest_json'])
 if not base.get('requirements'):
  return {'baseline_approved':False,'message':'Approve the first meeting scope before comparing follow-up changes.','added':[],'removed':[],'potential_out_of_scope':[]}
 b={x['text']:x for x in base.get('requirements',[])}; n={x['text']:x for x in latest.get('requirements',[])}
 added=[n[x] for x in n.keys()-b.keys()]; removed=[b[x] for x in b.keys()-n.keys()]
 modified=[]
 remaining_added=added.copy(); remaining_removed=removed.copy()
 for old_item in removed:
  best=None; best_score=0.0
  for new_item in remaining_added:
   score=difflib.SequenceMatcher(None,old_item['text'].lower(),new_item['text'].lower()).ratio()
   if score>best_score: best,best_score=new_item,score
  if best is not None and best_score>=0.52:
   modified.append({'before':old_item,'after':best,'similarity':round(best_score,2)})
   remaining_removed.remove(old_item); remaining_added.remove(best)
 return {'baseline_approved':True,'added':remaining_added,'removed':remaining_removed,'modified':modified,'unchanged_count':len(b.keys()&n.keys()),'potential_out_of_scope':remaining_added,'note':'Comparison is against the stored approved baseline, not the previous unapproved draft. Modified matches need human confirmation.'}
@app.post('/projects/{pid}/approve')
def approve(pid:str,a:ApprovalIn):
 with conn() as c:
  p=c.execute('SELECT latest_json FROM projects WHERE id=?',(pid,)).fetchone()
  if not p: raise HTTPException(404,'Project not found')
  if not a.approved: return {'approved':False,'sent':False,'message':'Changes requested; nothing was sent.'}
  c.execute('UPDATE projects SET baseline_json=latest_json,approved=1 WHERE id=?',(pid,))
  c.execute('INSERT INTO approvals(project_id,reviewer,approved_json) VALUES(?,?,?)',(pid,a.reviewer,p['latest_json']))
 return {'approved':True,'sent':False,'message':'Version approved and recorded. External sending is intentionally not configured.'}
