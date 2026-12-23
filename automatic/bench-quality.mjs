// One matched task per quality. Compare warm in-memory lookups on identical inputs.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {quality,catalog,gate} from './quality.mjs';
const rules=JSON.parse(readFileSync(new URL('./glossary.json',import.meta.url)));
const tasks=rules.map(([,terms])=>'review the proposed '+terms.split('|')[0]+' for the next release');
const state={watch:new Set(),aliases:new Map()};
const prepared=rules.map(([id,terms])=>[id,[id,...terms.split('|')].map(t=>' '+t+' ')]);
function scan(text){
  const padded=' '+text+' ';
  const explicit=[],other=[];
  for(const [id,terms] of prepared) {
    if(padded.includes(terms[0])) explicit.push(id);
    else if(terms.some(t=>padded.includes(t))) other.push(id);
  }
  return [...explicit,...other].slice(0,5).map(id=>catalog.get(id));
}
const lookup=t=>quality(t,state);
for(const t of tasks) assert.deepEqual(lookup(t),scan(t),t);
function time(fn){
  let seen=0;
  const start=performance.now();
  for(let n=0;n<150;n++) for(const t of tasks) seen+=fn(t).length;
  assert.ok(seen);
  return (performance.now()-start)*1000/tasks.length/150;
}
const a=[],b=[];
time(scan);time(lookup);
for(let i=0;i<7;i++){
  for(const f of i%2?[scan,lookup]:[lookup,scan]) (f===scan?a:b).push(time(f));
}
const median=values=>values.sort((x,y)=>x-y)[3];
const scanUs=median(a),lookupUs=median(b);
console.log({cases:tasks.length,scanUs,lookupUs,speedup:scanUs/lookupUs,
 meanGateBytes:tasks.reduce((sum,t)=>sum+Buffer.byteLength(gate(lookup(t))),0)/tasks.length});
