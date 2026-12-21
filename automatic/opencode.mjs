import {hint,marker} from './router.mjs';

async function apply(ctx,event) {
  try {
    if (event.parentID || !Array.isArray(event.messages)) return;
    const user=event.messages.findLast(m=>m.role==='user' && Array.isArray(m.content));
    if (!user || user.content.some(p=>p.text?.includes(marker))) return;
    const prompt=user.content.filter(p=>p.type==='text' && typeof p.text==='string' &&
      !p.text.startsWith('[tinypowers/')).map(p=>p.text).join('\n');
    const text=hint(prompt,'opencode');
    if (!text) return;
    if (event.sessionID && ctx.session.get) {
      const info=await ctx.session.get({sessionID:event.sessionID});
      if ((info?.data??info)?.parentID) return;
    }
    user.content.push({type:'text',text});
  } catch { /* do not fail a host turn on optional guidance */ }
}
export default {
  id:'super-agency',
  async setup(ctx) {
    if (!ctx.session?.hook) return;
    for(const name of ['context','compaction','generate']) {
      await ctx.session.hook(name,event=>apply(ctx,event));
    }
  }
};
