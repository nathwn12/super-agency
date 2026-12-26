import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const id = "super-agency";
const skillPath = fileURLToPath(new URL("../../SKILL.md", import.meta.url));
const description =
  "Route a task to specialist guidance, plan a fleet, and work the local knowledge profile with the native super-agency binary.";

export default {
  id,
  // Async because the host's transform registration is awaited.
  async setup(ctx) {
    const transform = ctx?.skill?.transform;
    if (typeof transform !== "function") return;
    const content = await readFile(skillPath, "utf8");
    try {
      await transform((editor) => {
        if (typeof editor?.get === "function" && editor.get(id)) return;
        editor.add({ id, name: "super-agency", description, path: skillPath, content });
      });
    } catch {
      // A rejected registration must never break host setup.
    }
  },
};
