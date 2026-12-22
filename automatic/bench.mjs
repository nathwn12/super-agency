// Compare two router directories on distinct requests. Time warm hint generation only.
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {hint} from './router.mjs';
const before=await import(pathToFileURL(resolve(process.argv[2],'router.mjs')));
const tasks=['Plan database migration with rollback, API tests, accessibility, SEO and performance budgets.',
  'Audit frontend accessibility and security for a payment API with regression tests.',
  'Build mobile app with authentication, analytics, privacy and marketing.',
  'Review documentation for a backend API.',
  'Design a product launch roadmap with branding and content strategy.'];
function run(fn,n){
  let bytes=0;
  const start=performance.now();
  for(let i=0;i<n;i++) bytes+=Buffer.byteLength(fn(tasks[i%tasks.length]+' Ticket '+i,'muse'));
  return {us:(performance.now()-start)*1000/n,bytes:bytes/n};
}
for(const fn of [before.hint,hint])run(fn,500);
const a=[],b=[];
for(let i=0;i<7;i++){
  for(const fn of i%2?[hint,before.hint]:[before.hint,hint])
    (fn===hint?b:a).push(run(fn,1500));
}
const median=xs=>xs.sort((x,y)=>x.us-y.us)[3];
const old=median(a),current=median(b);
console.log({old,current,speed:old.us/current.us,compression:old.bytes/current.bytes});
