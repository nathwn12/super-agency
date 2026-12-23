// One wave of independent deliverables. Lead integrates, verifies and schedules successors.
const jobs=args.jobs, reserved=args.reserved??0;
if(!Number.isInteger(reserved)||reserved<0||!Array.isArray(jobs)||jobs.length<2||jobs.length>31-reserved)
  throw Error("Expected 2..31 independent jobs within remaining seats");
const ids=new Set(), paths=[];
for(const j of jobs){
  if(typeof j.id!=="string"||!j.id.trim()||ids.has(j.id)||typeof j.task!=="string"||!j.task.trim()||!Array.isArray(j.writes??[]))throw Error("Invalid job");
  ids.add(j.id);
  for(const file of j.writes??[]){
    const p=file.trim().toLowerCase().replaceAll("\\","/");
    if(!p||p.includes(":")||p.split("/").some(k=>!k||k==="."||k===".."||/[. ]$/.test(k))||paths.some(k=>p===k||p.startsWith(k+"/")||k.startsWith(p+"/")))throw Error("Use exclusive workspace-relative paths");
    paths.push(p);
  }
}
phase("Execute independent jobs");
const results=await Promise.all(jobs.map(async j=>{
  const r=await agent({label:j.id,model:"muse-ember-1.1",effort:"max",
    input:"Single worker. No delegation. Follow inherited rules and Nathan's house rules. Never access D:, E:, Q:/PROJECTS/WORK or links there. REF read only. No publishing or external actions. "+(j.writes?.length?"Only edit these authorized files: "+JSON.stringify(j.writes):"Read only. Return your deliverable as text.")+" Task: "+j.task});
  if(!r||r.error_kind||r.error||!(r.text||r.summary))throw Error("Incomplete job "+j.id);
  return {id:j.id,text:r.text||r.summary,ref:r.ref??null};
}));
phase("Hand off for verification");
return {results};
