import {hint,marker} from './router.mjs';

// Session ancestry is immutable. Store only IDs and flags, never prompt text.
function handler(getSession) {
  const children=new Map();
  return async event=>{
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
    if (!ctx.session?.hook) return;
    const apply=handler(ctx.session.get && (sessionID=>ctx.session.get({sessionID})));
    for (const name of ['context','compaction','generate']) {
      await ctx.session.hook(name,apply);
    }
  }
};
