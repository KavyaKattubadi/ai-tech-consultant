from contextlib import asynccontextmanager
try:
    from apscheduler.schedulers.background import BackgroundScheduler
except ImportError:
    BackgroundScheduler = None
import asyncio, re
from fastapi import FastAPI, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
try:
    from anthropic import Anthropic
except ImportError:
    Anthropic = None
from .config import settings
from .db import init_db, connect
from .ingest import run_ingestion

scheduler=BackgroundScheduler() if BackgroundScheduler else None
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.scheduler_enabled and scheduler:
        scheduler.add_job(lambda: asyncio.run(run_ingestion()), 'cron', hour=2, minute=0, id='daily-knowledge-refresh', replace_existing=True)
        scheduler.start()
    yield
    if scheduler and scheduler.running: scheduler.shutdown(wait=False)
app=FastAPI(title='AI Tech Consultant — Knowledge Brain',version='1.0.0',lifespan=lifespan)
_running=False

class Question(BaseModel): question: str = Field(min_length=4,max_length=4000)
class ExpertAnswer(BaseModel): answer: str = Field(min_length=3,max_length=12000)

@app.get('/health')
def health(): return {'status':'ok','service':'knowledge-brain'}

@app.post('/ingestion/run')
def start_ingestion(background: BackgroundTasks):
    global _running
    if _running: raise HTTPException(409,'An ingestion run is already active')
    _running=True
    async def job():
        global _running
        try: await run_ingestion()
        finally: _running=False
    background.add_task(job)
    return {'accepted':True,'message':'Polite sitemap ingestion queued'}

@app.get('/ingestion/status')
def ingestion_status():
    with connect() as con:
        row=con.execute('SELECT * FROM ingestion_runs ORDER BY started_at DESC LIMIT 1').fetchone()
        return dict(row) if row else {'status':'not_started'}

@app.get('/articles')
def articles(limit:int=50):
    with connect() as con:
        rows=con.execute("SELECT url,title,status,fetched_at FROM articles ORDER BY title LIMIT ?",(min(max(limit,1),200),)).fetchall()
        return {'items':[dict(r) for r in rows]}

@app.post('/ask')
def ask(payload:Question):
    with connect() as con:
        try:
            terms=re.findall(r"[A-Za-z0-9]+", payload.question)
            query=" OR ".join('"'+t+'"' for t in terms[:12])
            rows=con.execute("SELECT a.url,a.title,a.content,a.image_urls FROM article_fts f JOIN articles a ON a.url=f.url WHERE article_fts MATCH ? AND a.status='active' ORDER BY rank LIMIT 6",(query,)).fetchall()
        except Exception:
            rows=[]
        if not rows:
            rows=con.execute("SELECT url,title,content,image_urls FROM articles WHERE status='active' AND (title LIKE ? OR content LIKE ?) LIMIT 5",('%'+payload.question[:40]+'%','%'+payload.question[:40]+'%')).fetchall()
    with connect() as con:
        expert_rows=con.execute("SELECT question,answer FROM expert_memory WHERE question LIKE ? OR answer LIKE ? ORDER BY id DESC LIMIT 3",('%'+payload.question.split()[0]+'%','%'+payload.question.split()[0]+'%')).fetchall()
    if not rows and not expert_rows:
        return {'answer':"I couldn't find reliable support for this in the indexed help centre. I've created an expert follow-up.",'citations':[],'confidence':'low','escalation_id':create_escalation(payload.question,'No relevant article or expert-memory entry was retrieved.')}
    context='\n\n'.join(f"SOURCE {i+1}: {r['title']}\nURL: {r['url']}\nCONTENT: {r['content'][:7000]}" for i,r in enumerate(rows))
    if expert_rows:
        context += '\n\n' + '\n\n'.join(f"PREVIOUS EXPERT ANSWER {i+1}: Question: {r['question']}\nAnswer: {r['answer']}" for i,r in enumerate(expert_rows))
    answer=''
    if settings.anthropic_api_key:
        try:
            client=Anthropic(api_key=settings.anthropic_api_key) if Anthropic else None
            if client is None: raise RuntimeError("Install anthropic SDK to enable Claude")
            msg=client.messages.create(model=settings.claude_model,max_tokens=900,system="You are a careful product support expert. Answer only from supplied sources. If sources do not support the answer, say you do not know. Cite claims using [1], [2] corresponding to source numbers. Never invent product behavior.",messages=[{'role':'user','content':f"Question: {payload.question}\n\nSources:\n{context}"}])
            answer=''.join(b.text for b in msg.content if getattr(b,'type',None)=='text')
        except Exception as exc:
            answer=f"Claude API unavailable ({type(exc).__name__}). Retrieved evidence is shown below; no answer was generated."
    else:
        answer="Relevant help-centre material was retrieved. Add ANTHROPIC_API_KEY to enable Claude-generated answers. Review the cited articles before replying."
    unknown=any(term in answer.lower() for term in ['i do not know','i don’t know','not enough information','cannot determine','not supported by the sources'])
    escalation_id=create_escalation(payload.question,answer) if unknown else None
    citations=[{'number':i+1,'title':r['title'],'url':r['url']} for i,r in enumerate(rows)]
    citations += [{'type':'expert_memory','title':'Previously approved expert answer','url':None} for _ in expert_rows]
    return {'answer':answer,'citations':citations,'confidence':'low' if unknown else 'review_required','escalation_id':escalation_id}

def create_escalation(question:str,context:str):
    with connect() as con:
        cur=con.execute('INSERT INTO escalations(question,context) VALUES(?,?)',(question,context))
        return cur.lastrowid

@app.post('/escalations')
def create_escalation_api(payload:Question):
    return {'escalation_id':create_escalation(payload.question,'Created by API request'),'status':'open'}

@app.get('/escalations')
def list_escalations():
    with connect() as con:
        return {'items':[dict(r) for r in con.execute('SELECT * FROM escalations ORDER BY id DESC').fetchall()]}

@app.post('/escalations/{escalation_id}/resolve')
def resolve_escalation(escalation_id:int,payload:ExpertAnswer):
    with connect() as con:
        row=con.execute('SELECT question FROM escalations WHERE id=?',(escalation_id,)).fetchone()
        if not row: raise HTTPException(404,'Escalation not found')
        con.execute("UPDATE escalations SET status='resolved',expert_answer=?,resolved_at=CURRENT_TIMESTAMP WHERE id=?",(payload.answer,escalation_id))
        con.execute('INSERT INTO expert_memory(question,answer) VALUES(?,?)',(row['question'],payload.answer))
    return {'resolved':True,'memory_updated':True}
