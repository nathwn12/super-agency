// No model calls. Only the existing local proof checker runs, never submitted commands.
import {requirements} from './router.mjs';
import {catalog,home} from './quality.mjs';
import {readFileSync,writeFileSync,renameSync,unlinkSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';

function proof(data) {
  const script=fileURLToPath(new URL('../proof.py',import.meta.url));
  const names=process.env.SUPER_AGENCY_PYTHON ? [process.env.SUPER_AGENCY_PYTHON] :
    process.platform==='win32' ? ['python','py','python3'] : ['python3','python'];
  let result;
  for(const name of names) {
    result=spawnSync(name,['-I','-B',script],{input:JSON.stringify(data),encoding:'utf8'});
    if(result.error?.code!=='ENOENT') break;
  }
  if(result.error) throw Error('Cannot run proof checker. Set SUPER_AGENCY_PYTHON to the Python executable.');
  if(result.status!==0) throw Error(result.stderr?.trim().split('\n').at(-1)||'proof unavailable');
  return result.stdout.trim();
}

function update(ids,aliases={}) {
  mkdirSync(home,{recursive:true});
  const file=join(home,'quality.json'),temp=file+'.'+process.pid;
  let state={watch:[],aliases:{}};
  try { state=JSON.parse(readFileSync(file,'utf8')); }
  catch(e) { if(e.code!=='ENOENT') throw e; }
  const watch=[...new Set([...ids,...state.watch])].filter(id=>catalog.has(id));
  const next=JSON.stringify({watch,aliases:{...state.aliases,...aliases}},null,2);
  if(Buffer.byteLength(next)>32768) throw Error('quality profile full');
  writeFileSync(temp,next,{flag:'wx',mode:0o600});
  try { renameSync(temp,file); } catch(e) { unlinkSync(temp);throw e; }
}

function run(mode,source) {
  if(!mode) return requirements(source);
  if(mode==='list') return [...catalog.values()];
  const {task,files,receipts,digest,alias,id}=JSON.parse(source);
  if(mode==='teach'){
    if(typeof alias!=='string'|| !/^[a-z0-9]{2,32}( [a-z0-9]{1,32}){0,2}$/.test(alias)||!catalog.has(id))
      throw Error('expected a literal phrase and known quality ID');
    update([],{[alias]:id});
    return {alias,id};
  }
  if(!['plan','verify'].includes(mode)||!Array.isArray(files)||!files.length) throw Error('expected plan or verify and files');
  const rows=requirements(task);
  if(!rows.length) throw Error('no quality matched; define checks explicitly with proof.py');
  const contract=Object.fromEntries(rows.sort((a,b)=>a.id.localeCompare(b.id)).map(({id,check})=>[id,{check,files}]));
  const current=proof({contract});
  if(mode==='plan') return {contract,digest:current};
  if(!digest||current!==digest) throw Error('inputs changed; re-plan and rerun');
  const failed=rows.filter(({id})=>receipts?.[id]?.passed===false &&
    receipts[id].digest===digest && typeof receipts[id].evidence==='string' &&
    receipts[id].evidence.trim()).map(r=>r.id);
  if(failed.length){
    if(!process.argv.includes('--no-learn')) update(failed);
    throw Error('repair and retest: '+failed.join(', '));
  }
  if(!receipts||Array.isArray(receipts)||rows.some(({id})=>typeof receipts[id]?.evidence!=='string'))
    throw Error('missing evidence');
  return {result:proof({contract,digest,receipts})};
}
try { console.log(JSON.stringify(run(process.argv[2],readFileSync(0,'utf8')))); }
catch(e) { console.error(e.message);process.exitCode=1; }
