import {describe,it,expect} from 'vitest';
import {classify,reviewDraft} from './agent.js';
import {db} from './db.js';

describe('email classification',()=>{
 it('classifies billing requests',()=>expect(classify('Please refund my invoice')).toBe('billing_refund'));
 it('classifies complaints',()=>expect(classify('I am unhappy with the service')).toBe('complaint'));
 it('classifies sales enquiries',()=>expect(classify('Please send pricing for a quote')).toBe('sales_quote'));
 it('classifies access issues',()=>expect(classify('I cannot log into my account')).toBe('account_access'));
});

describe('human approval and autonomy gate',()=>{
 it('enables only after 20 unchanged sends and revokes after an edit',()=>{
  const category='test_autonomy_gate';
  db.prepare('DELETE FROM autonomy WHERE category=?').run(category);
  const emailId=Number(db.prepare('INSERT INTO emails(subject,sender,body,category) VALUES(?,?,?,?)').run('Test','test@example.com','Test body',category).lastInsertRowid);
  let twentieth:any;
  for(let i=1;i<=20;i++){
   const body='Approved unchanged reply';
   const draftId=Number(db.prepare('INSERT INTO drafts(email_id,body,original_body) VALUES(?,?,?)').run(emailId,body,body).lastInsertRowid);
   twentieth=reviewDraft(draftId,'send');
   if(i===19) expect((twentieth.autonomy as any).enabled).toBe(0);
  }
  expect((twentieth.autonomy as any).enabled).toBe(1);
  const editedId=Number(db.prepare('INSERT INTO drafts(email_id,body,original_body) VALUES(?,?,?)').run(emailId,'Draft','Draft').lastInsertRowid);
  const editResult=reviewDraft(editedId,'edit','Human corrected reply');
  expect(editResult.autonomyRevoked).toBe(true);
  const state=db.prepare('SELECT streak,enabled FROM autonomy WHERE category=?').get(category) as {streak:number;enabled:number};
  expect(state.streak).toBe(0); expect(state.enabled).toBe(0);
  db.prepare('DELETE FROM autonomy WHERE category=?').run(category);
  db.prepare('DELETE FROM emails WHERE id=?').run(emailId);
 });
});
