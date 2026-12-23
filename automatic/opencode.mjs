import {hint,marker,requirements,select} from './router.mjs';

// Session ancestry is immutable. Store only IDs and flags, never prompt text.
function handler(getSession) {
  const children=new Map();
  return async (event,kind)=>{
    try {
      if (event.parentID || !Array.isArray(event.messages)) return;
      const user=event.messages.findLast(m=>(m.role??m.info?.role)==='user');
      const parts=user?.content??user?.parts;
      if (!Array.isArray(parts) || parts.some(p=>p.text?.includes(marker))) return;
      const prompt=parts.filter(p=>p.type==='text' && typeof p.text==='string' &&
        !p.synthetic && !p.text.startsWith('[tinypowers/')).map(p=>p.text).join('\n');
      const text=hint(prompt,'opencode');
      if (!text) return;
      const id=event.sessionID??user.info?.sessionID;
      if (id && getSession) {
        if (!children.has(id)) {
          const result=await getSession(id);
          if (!result || result.error || result.data===null) return;
          if (children.size>=256) children.clear();
          children.set(id,Boolean((result.data??result).parentID));
        }
        if (children.get(id)) return;
      }
      if(kind==='compaction' && Array.isArray(event.system)){
        const note=marker+' Preserve active constraints, verified outcomes, remaining checks and outstanding worker IDs. Do not dispatch during summarization.';
        if(!event.system.some(part=>part.text===note)) event.system.push({type:'text',text:note});
        return;
      }
      parts.unshift({type:'text',text});
    } catch { /* optional guidance cannot block the host */ }
  };
}

export const SuperAgencyPlugin=async ({client}={})=>{
  const apply=handler(client?.session?.get && (id=>client.session.get({path:{id}})));
  return {'experimental.chat.messages.transform':async (_,output)=>apply(output)};
};

export default {
  id:'super-agency',server:SuperAgencyPlugin,
  async setup(ctx) {
    if (ctx.command?.transform && ctx.session?.prompt) {
      await ctx.command.transform(editor=>editor.add({
        name:'sa-check',description:'Preview relevant quality checks without executing work',
        execute:async ({sessionID,prompt,delivery})=>{
          const task=prompt.text??'';
          const checks=requirements(task);
          const body=checks.length ? JSON.stringify(checks) : 'No matching checks. Ask for a more specific task.';
          await ctx.session.prompt({...prompt,sessionID,delivery,
            text:marker+' inline. No tools or delegation. Show the following proposed checks and failure modes. Mark all unverified. Do not perform the task. '+body});
        }
      }));
    }
    if (ctx.tool?.transform) {
      await ctx.tool.transform(editor=>editor.add({
        name:'sa_quality',description:'Look up Super Agency specialist roles and failure checks for a task. Read-only. No dispatch.',
        input:{type:'object',properties:{task:{type:'string'}},required:['task'],additionalProperties:false},
        options:{codemode:true},
        execute:async ({task})=>({content:JSON.stringify({roles:select(task)?.roles??[],checks:requirements(task)})})
      }));
    }
    if (!ctx.session?.hook) return;
    const apply=handler(ctx.session.get && (sessionID=>ctx.session.get({sessionID})));
    for (const name of ['context','compaction','generate']) {
      await ctx.session.hook(name,event=>apply(event,name));
    }
  }
};
