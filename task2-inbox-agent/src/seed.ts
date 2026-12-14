import 'dotenv/config';
import fs from 'node:fs';
import {db} from './db.js';
const rows=JSON.parse(fs.readFileSync('data/customer_emails.json','utf8')) as {subject:string;sender:string;body:string}[];
const insert=db.prepare('INSERT INTO emails(subject,sender,body) VALUES(?,?,?)');
const tx=db.transaction(()=>{const count=(db.prepare('SELECT COUNT(*) n FROM emails').get() as {n:number}).n;if(count>=50)return;for(const e of rows)insert.run(e.subject,e.sender,e.body);});
tx(); console.log(`Loaded ${rows.length} realistic sample customer emails (if inbox was empty).`);
