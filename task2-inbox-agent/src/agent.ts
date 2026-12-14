import Anthropic from '@anthropic-ai/sdk';
import {z} from 'zod';
import {db} from './db.js';
const API=process.env.KNOWLEDGE_API_URL || 'http://localhost:8001';
const client=process.env.ANTHROPIC_API_KEY ? new Anthropic({apiKey:process.env.ANTHROPIC_API_KEY}) : null;
export const categories=['how_to','billing_refund','complaint','sales_quote','project_request','follow_up','account_access','other'] as const;
export function classify(text:string):typeof categories[number]{
 const t=text.toLowerCase();
 if(/refund|invoice|payment|billing|cancel|subscription/.test(t)) return 'billing_refund';
 if(/angry|unhappy|complaint|terrible|poor service|not working/.test(t)) return 'complaint';
 if(/quote|price|pricing|cost|proposal/.test(t)) return 'sales_quote';
 if(/new website|build|feature|custom|integration|project/.test(t)) return 'project_request';
 if(/follow.?up|checking in|update on|status of/.test(t)) return 'follow_up';
 if(/login|password|account|access|locked/.test(t)) return 'account_access';
 if(/how do|how can|where do|steps|configure|setting/.test(t)) return 'how_to';
 return 'other';
}
async function knowledge(question:string){
 try { const r=await fetch(`${API}/ask`,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({question}),signal:AbortSignal.timeout(12000)}); if(!r.ok) throw new Error(`Knowledge API ${r.status}`); return await r.json() as {answer:string,citations:unknown[]}; }
 catch(e){return {answer:'Knowledge service unavailable. Do not make product-specific claims; ask a human to verify.',citations:[]};}
}
export async function draftForEmail(emailId:number){
 const email=db.prepare('SELECT * FROM emails WHERE id=?').get(emailId) as {id:number;subject:string;body:string;category:string}|undefined;
 if(!email) throw new Error('Email not found');
 const category=classify(`${email.subject}\n${email.body}`);
 db.prepare('UPDATE emails SET category=?,status=? WHERE id=?').run(category,'classified',emailId);
 const facts=await knowledge(email.body);
 const examples=db.prepare("SELECT original,final FROM feedback WHERE category=? AND action IN ('edit','send') ORDER BY id DESC LIMIT 3").all(category) as {original:string;final:string}[];
 let body=`Hello,\n\nThank you for contacting us.\n\n${facts.answer}\n\nIf you can share any additional details, we will be happy to help.\n\nBest regards,\nCustomer Support`;
 if(client){
  try {const msg=await client.messages.create({model:process.env.CLAUDE_MODEL||'claude-sonnet-4-5',max_tokens:650,system:'Draft a concise, empathetic customer-support email. Use only the knowledge result for product facts. If knowledge is unavailable or insufficient, say a team member will verify. Never promise refunds, timelines, discounts, or outcomes not explicitly supported. Learn tone and phrasing from the human-approved examples, but do not copy unrelated facts. Return only the email body.',messages:[{role:'user',content:`Subject: ${email.subject}\nCustomer email: ${email.body}\nKnowledge result: ${facts.answer}\nCitations: ${JSON.stringify(facts.citations)}\nHuman-approved examples for this category: ${JSON.stringify(examples)}`} ]}); body=msg.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');}catch{/* safe template remains */}
 }
 const result=db.prepare('INSERT INTO drafts(email_id,body,original_body,knowledge_json) VALUES(?,?,?,?)').run(emailId,body,body,JSON.stringify(facts.citations));
 db.prepare("UPDATE emails SET status='drafted' WHERE id=?").run(emailId);
 const draftId=Number(result.lastInsertRowid);
 const autonomy=db.prepare('SELECT enabled FROM autonomy WHERE category=?').get(category) as {enabled:number}|undefined;
 if(autonomy?.enabled===1){
  const autoResult=reviewDraft(draftId,'send');
  return {draftId,category,body,knowledge:facts,autoSent:true,autoResult};
 }
 return {draftId,category,body,knowledge:facts,autoSent:false};
}
export function reviewDraft(draftId:number,action:'send'|'edit'|'reject',finalBody?:string){
 const draft=db.prepare('SELECT d.*,e.category FROM drafts d JOIN emails e ON e.id=d.email_id WHERE d.id=?').get(draftId) as any;
 if(!draft) throw new Error('Draft not found');
 const edited=action==='edit' || (action==='send' && finalBody!==undefined && finalBody!==draft.original_body);
 const final=edited ? (finalBody||'') : draft.body;
 if(edited && !final.trim()) throw new Error('Edited reply cannot be empty');
 db.prepare('INSERT INTO feedback(email_id,draft_id,action,original,final,category) VALUES(?,?,?,?,?,?)').run(draft.email_id,draftId,action,draft.original_body,final,draft.category);
 if(action==='reject'){
  db.prepare('INSERT INTO autonomy(category,streak,enabled,quality_failures) VALUES(?,0,0,1) ON CONFLICT(category) DO UPDATE SET streak=0,enabled=0,quality_failures=quality_failures+1,updated_at=CURRENT_TIMESTAMP').run(draft.category);
  db.prepare("UPDATE drafts SET status='rejected' WHERE id=?").run(draftId);
  return {status:'rejected',autonomyRevoked:true};
 }
 if(edited){
  db.prepare('INSERT INTO autonomy(category,streak,enabled,quality_failures) VALUES(?,0,0,1) ON CONFLICT(category) DO UPDATE SET streak=0,enabled=0,quality_failures=quality_failures+1,updated_at=CURRENT_TIMESTAMP').run(draft.category);
  db.prepare('INSERT INTO sent(email_id,body,mode) VALUES(?,?,?)').run(draft.email_id,final,'human_edited_demo_outbox');
  db.prepare("UPDATE drafts SET body=?,status='sent' WHERE id=?").run(final,draftId);
  db.prepare("UPDATE emails SET status='sent' WHERE id=?").run(draft.email_id);
  return {status:'edited_and_sent_to_demo_outbox',autonomyRevoked:true};
 }
 db.prepare('INSERT INTO autonomy(category,streak,enabled) VALUES(?,1,0) ON CONFLICT(category) DO UPDATE SET streak=streak+1,enabled=CASE WHEN streak+1>=20 THEN 1 ELSE enabled END,quality_failures=0,updated_at=CURRENT_TIMESTAMP').run(draft.category);
 db.prepare('INSERT INTO sent(email_id,body,mode) VALUES(?,?,?)').run(draft.email_id,final,'human_approved_demo_outbox');
 db.prepare("UPDATE drafts SET status='sent' WHERE id=?").run(draftId);
 db.prepare("UPDATE emails SET status='sent' WHERE id=?").run(draft.email_id);
 const autonomy=db.prepare('SELECT * FROM autonomy WHERE category=?').get(draft.category);
 return {status:'sent_to_demo_outbox',unchanged:true,autonomy};
}
