# skills

Claude Code skills: reusable instruction sets that Claude loads when a task matches. One skill is one folder with a
`SKILL.md` (and sometimes scripts or references). The `description` in its frontmatter tells Claude when to use it.

## Quick start

1. Install the dependencies the skills use (plugins and MCP servers are not in this repo): see
   [AGENT_INSTALL.md](AGENT_INSTALL.md), section 1.
2. Copy the folders you want into `~/.claude/skills/` (`%USERPROFILE%\.claude\skills\` on Windows). Take what you need, not everything.
3. Start a new Claude Code session; skills load at startup. Check by asking "which skills do you have?".

Or hand it to your agent: "install skills from this repo following `skills/AGENT_INSTALL.md`". It will ask what to take.

## Things to know

- **Reply language.** Several skills of the author tell Claude to answer in Russian and briefly (`chat-core`, `team-build`,
  `site-design`, `mcp-router`, ...). Change the "Reply to the user in ..." line in the `SKILL.md` for another language.
- **`team-build` and `site-design` work as a pair.** They lean on third-party skills and tools (ponytail, caveman, impeccable,
  graphify, context7, playwright, design-taste-frontend). Without them they degrade gracefully: missing steps are skipped.
  For Codex and other agents see the "Compatibility" section of `team-build`.
- **`mcp-router` is a template.** Write your own MCP servers into it, otherwise it does not know what you have connected.
- **Third-party skills** keep their own licenses: see [../THIRD_PARTY.md](../THIRD_PARTY.md).
- **Not verified on a clean machine.** A skill that references a missing file or tool is a bug: please open an issue.

## Catalog (46 skills)

### Core: building projects and tool use
| Skill | What it does | Triggers on |
|---|---|---|
| [team-build](team-build/) | Builds a project with parallel sub-agents: contracts, layers, tests, verification. Small tasks run without a team | "build a site / app / bot", any code generation |
| [site-design](site-design/) | Extension of `team-build` for sites and UI: design directions, photos, 3D rules, 390 px check | any site or interface work |
| [chat-core](chat-core/) | Short answers, parallel tool calls, text before screenshots, cheap models for routine work | every message |
| [mcp-router](mcp-router/) | Picks which MCP servers to load per task and leaves the rest alone. Template: fill in your servers | a task that needs external tools |
| [skill-finder](skill-finder/) | Finds and vets skills, plugins and MCP servers: installed first, then the web; installs only after your OK | "find a skill for ..." |
| [skill-tune](skill-tune/) | Makes the smallest fix to a skill after a complaint or a repeated mistake, with a backup | "the skill did it wrong", "improve the skill" |

### Code and engineering
| Skill | What it does |
|---|---|
| [coding](coding/) | General rules for writing, editing and refactoring code |
| [python](python/) | Python: venv, pip, pathlib, typing, pytest, packaging, Windows quirks |
| [mcp-dev](mcp-dev/) | Building MCP servers: tool design, stdio, FastMCP, permissions and safety |
| [web-dev](web-dev/) | HTML/CSS/JS, frameworks, simple backends, responsive layout, forms, deployment |
| [java-gradle](java-gradle/) | Java and Gradle: JDK versions, build failures, dependencies, IDE import |
| [code-review](code-review/) | Review of code, a diff or a PR: correctness, security, error handling, tests |
| [debugging](debugging/) | Root-causing bugs: narrow down, reproduce, do not guess |
| [git-workflow](git-workflow/) | Commits, branches, merges, rebases, conflicts, undoing mistakes, `.gitignore` |
| [verification-loop](verification-loop/) | Verifies a session's work before claiming it is done (MIT) |

### Context and tokens
| Skill | What it does |
|---|---|
| [graphify](graphify/) | Builds a knowledge graph of code and docs: query the graph instead of rereading the repo. Needs `pip install graphifyy` |
| [cco](cco/) | What a session costs and where tokens go, plus ways to cut it (MIT) |
| [context-budget](context-budget/) | Audits context use across agents, skills and MCP servers; prioritized savings |
| [strategic-compact](strategic-compact/) | Suggests when to compact context manually so it survives task phases |
| [token-check](token-check/) | Estimates tokens of a text, a file or the conversation |
| [token-efficiency](token-efficiency/) | Token-saving rules: call budgets, one-pass coding, read before write |
| [arena](arena/) | N sub-agents solve one task and a judge picks the best (`--quick` for 16) |

### Web design, animation and 3D on the web
| Skill | What it does |
|---|---|
| [unslop](unslop/) | Turns AI-looking UI into a designed interface (CC-BY-4.0) |
| [gsap-scrolltrigger](gsap-scrolltrigger/) | GSAP and ScrollTrigger animation |
| [threejs-fundamentals](threejs-fundamentals/) | Three.js scene, camera, renderer, animation loop, math |
| [threejs-geometry](threejs-geometry/) | Geometry: shapes, 3D text, buffers, instancing, points and lines |
| [threejs-materials](threejs-materials/) | Materials: PBR, toon, blending, environment response |
| [threejs-lighting](threejs-lighting/) | Lights, shadows, HDR environments, probes |
| [threejs-textures](threejs-textures/) | Textures, color spaces, UVs, render targets |
| [threejs-loaders](threejs-loaders/) | Loading models and textures: glTF, Draco, KTX2, HDR, caching |
| [threejs-animation](threejs-animation/) | Keyframes, skeletons, morph targets, procedural motion |
| [threejs-interaction](threejs-interaction/) | Raycasting, camera controls, gizmos, drag, selection |
| [threejs-shaders](threejs-shaders/) | Custom GLSL shaders, uniforms, TSL on WebGPU |
| [threejs-postprocessing](threejs-postprocessing/) | Bloom, depth of field, SSAO, custom screen effects |
| [threejs-performance](threejs-performance/) | Measuring and speeding up: draw calls, instancing, LOD, memory |
| [threejs-react-three-fiber](threejs-react-three-fiber/) | Three.js from React: R3F and drei |
| [threejs-asset-pipeline](threejs-asset-pipeline/) | Preparing 3D assets: compression, simplification, conversion |

### 3D, drawing, games
| Skill | What it does |
|---|---|
| [blender](blender/) | Blender: modeling, materials, rigging, animation, `bpy` scripts |
| [drawing](drawing/) | Sketches, SVG, pixel art, icons, character and scene design |
| [minecraft-mod](minecraft-mod/) | Minecraft mods: gameplay, GUIs, blocks, items, entities |

### Other
| Skill | What it does |
|---|---|
| [browser](browser/) | Reading pages, forms, browser automation; asks before submitting or paying |
| [research](research/) | Web research: comparing options, fact-checking, sources |
| [writing](writing/) | Messages, emails, letters, posts, short documents (Russian, Slovak, English) |
| [prompt-writing](prompt-writing/) | Writing and improving prompts for AI tools and agents |
| [spreadsheets](spreadsheets/) | Excel, Google Sheets, CSV: formulas, cleanup, pivots |
| [pc-control](pc-control/) | Operating a Windows PC: files, apps, settings, processes |

## Not included

`design-taste-frontend` (the third-party `taste-skill`) is not bundled; install it from upstream with the command in
`AGENT_INSTALL.md`. The author's personal design library, photo script and API keys are not in this repo, and
`site-design` works without them.

Русская версия: [README.ru.md](README.ru.md).