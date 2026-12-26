import { fileURLToPath } from "node:url";

const exePath = fileURLToPath(new URL("../../super-agency.exe", import.meta.url));
const skillPath = fileURLToPath(new URL("../../SKILL.md", import.meta.url));

const skill = {
  name: "super-agency",
  description: "Route a task to specialist guidance or plan a fleet with the local super-agency binary.",
  path: skillPath,
  executable: exePath,
};

const tool = {
  name: "super_agency",
  description: "Run super-agency commands natively: route, prepare, brief, full, batch, fleet, library, rules, connections, check, recall, validate, capture, promote, dispatch, proof. No Python or adjacent scripts required; dispatch --store is a documented gap.",
  executable: exePath,
  skill: skillPath,
};

const command = {
  name: "super-agency",
  description: "Run the super-agency specialist router.",
  executable: exePath,
  skill: skillPath,
};

export default {
  id: "super-agency",
  setup(ctx) {
    if (!ctx || typeof ctx !== "object") return;
    const register = (group, fn) => {
      const target = ctx[group];
      if (target && typeof target.transform === "function") target.transform(fn);
    };
    register("skill", (skills) => (Array.isArray(skills) ? [...skills, skill] : [skill]));
    register("tool", (tools) => ({ ...(tools && typeof tools === "object" ? tools : {}), super_agency: tool }));
    register("command", (commands) => ({ ...(commands && typeof commands === "object" ? commands : {}), "super-agency": command }));
  },
};
