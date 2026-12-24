// Native Muse PreToolUse. No disk access or transcript parsing.
const read = new Set(('read_file search read_memory read_skill web_fetch web_search work_status work_list work_stop cron_list get_goal create_goal update_goal report_progress write_todos nothing_to_do submit_reminder_decision request_user_input subagent_status subagent_wait subagent_read_result subagent_send_message subagent_cancel mcp__donsetch__web_fetch mcp__donsetch__web_search').split(' '));
function deny(reason) {
  console.error(reason);
  process.exitCode=2;
}
let raw='';
for await(const chunk of process.stdin) raw+=chunk;
try {
  const {tool_name:name,agent_type:role,agent_id:id,tool_input:input}=JSON.parse(raw);
  const worker=role==='general-purpose' && !!id;
  const manager=role==='manager' && !!id;
  if(name==='workflow') deny('Use native managers and workers only.');
  else if(name==='subagent_spawn'){
    const expected=manager?'general-purpose':'manager';
    // Muse can label the receipt with role while defaulting agent_type to general-purpose.
    if(worker||input?.role!==expected||input?.subagent_type!==expected)
      deny(worker?'Workers cannot delegate. Return to your manager.':'Use role '+expected+' and subagent_type '+expected+'.');
  } else if(!worker && !read.has(name)){
    deny('Implementation belongs to general-purpose workers. '+(manager?'Spawn a general-purpose worker now.':'Spawn a manager now with worker seats.')+' No inline fallback. If delegation is prohibited, report the conflict.');
  }
} catch { deny('Invalid Muse hook payload. Stop and report the guard error.'); }
