"""Run the same 20 cases against two Claude models and save raw evidence.
Usage: python scripts/compare_models.py --models MODEL_A MODEL_B --task task1-knowledge-brain
Requires ANTHROPIC_API_KEY and `pip install anthropic`.
"""
import argparse, json, os, time
from pathlib import Path
from anthropic import Anthropic

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'task1-knowledge-brain':ROOT/'evaluations/task1-knowledge-brain.json',
 'task2-inbox-agent':ROOT/'evaluations/task2-inbox-agent.json',
 'task3-meeting-to-scope':ROOT/'evaluations/task3-meeting-to-scope.json'
}

def prompt_for(task, case):
 if task=='task1-knowledge-brain':
  return 'Answer the support question only from the evidence supplied. If no evidence is supplied, abstain and say what must be checked. Include citations only when evidence exists.\nQuestion: '+case['input']
 if task=='task2-inbox-agent':
  return 'Write a concise, empathetic customer email reply. Do not invent policy, prices, refunds, or timelines. If facts are missing, ask for verification.\nCustomer email: '+case['input']
 return 'Act as a scope analyst. Extract the stated requirement, preserve uncertainty, and identify what needs clarification. Do not invent facts or commitments.\nMeeting note: '+case['input']

def main():
 p=argparse.ArgumentParser();p.add_argument('--models',nargs=2,required=True);p.add_argument('--task',choices=FILES,required=True);p.add_argument('--limit',type=int,default=20);a=p.parse_args()
 if not os.getenv('ANTHROPIC_API_KEY'): raise SystemExit('Set ANTHROPIC_API_KEY in your environment first; do not paste it into chat.')
 cases=json.loads(FILES[a.task].read_text())[:a.limit]; client=Anthropic(api_key=os.environ['ANTHROPIC_API_KEY'])
 out=ROOT/'evaluation-results';out.mkdir(exist_ok=True)
 path=out/f"{a.task}-{a.models[0]}-vs-{a.models[1]}.jsonl"
 with path.open('w',encoding='utf-8') as f:
  for model in a.models:
   for case in cases:
    started=time.perf_counter()
    try:
     response=client.messages.create(model=model,max_tokens=900,messages=[{'role':'user','content':prompt_for(a.task,case)}])
     elapsed=round(time.perf_counter()-started,3)
     text=''.join(x.text for x in response.content if getattr(x,'type',None)=='text')
     row={'case_id':case['id'],'task':a.task,'model':model,'latency_seconds':elapsed,'input_tokens':response.usage.input_tokens,'output_tokens':response.usage.output_tokens,'response':text,'manual_score':None,'review_notes':None}
    except Exception as e:
     row={'case_id':case['id'],'task':a.task,'model':model,'error':str(e),'manual_score':0,'review_notes':'Request failed; investigate before scoring.'}
    f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush()
 print(f'Saved raw results to {path}. Manually score outputs against the expected behaviors in the matching evaluation JSON. Add actual current model prices before calculating cost.')
if __name__=='__main__': main()
