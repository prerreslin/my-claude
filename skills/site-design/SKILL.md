---
name: site-design
description: "Use with team-build for any site or UI work: design directions, design library, photos, 3D rules, UI finish checks. Load only for sites/UI, not for backend or games."
---

# Site / UI design (extension of team-build)

Reply to the user in Russian, short.

## Skills
impeccable (process: shape, polish, audit), design-taste-frontend (layout rules, real-browser checker and finish gate, `redesign-existing-projects` mode, own photo/icon/effect library; needs Node 22+ and Chrome), threejs-* (load only what the scene needs), gsap-scrolltrigger, interview-me (if the brief is vague; skip if absent). Frontend agent loads impeccable AND design-taste-frontend; impeccable drives the steps, taste supplies layout/visual rules and its gate. Conflict: follow the user's reference and styles.md. Redesign of an existing site: start with taste `redesign-existing-projects`.

## Flow
1. interview-me if vague -> impeccable shape (plan UX before code) -> build -> impeccable polish -> impeccable audit. Verify in a real browser (playwright text snapshot; screenshot only to judge looks).
2. A reference matters more than the skill: make sure there are 3-5 reference screenshots of sites the user likes and the user's own photos. None: ask once.
3. Design library `<design-refs>` = the user's own folder with styles.md, refs.md, used.md and screenshots (ask for its path; if they have none, skip this library step and work from their 3-5 reference screenshots):
   - read styles.md; pick 3-5 matching entries from refs.md for the site type; read used.md. No ref for the site type: say so, ask for one.
   - one concept sentence; propose 3 directions (different style number and concept), user picks. Never reuse the style of the last two lines in used.md.
   - follow the site-type table and 3D rules in styles.md: 3D only at the allowed level, always with static fallback, mobile fallback, reduced-motion skip.
   - after the pick append to used.md: date | project | style number | concept sentence.
   - unsure which skill pair is better: arena --quick once on the same brief, note the winner in used.md.
4. 3D (only where styles.md allows): load threejs-fundamentals + only needed threejs-* skills (materials, shaders, postprocessing, performance, react-three-fiber) and gsap-scrolltrigger for scroll scenes. Check frame rate and page weight before showing. img2threejs is NOT installed: ask before installing.
5. React/shadcn site: blocks from the user's local component registry if they have one (e.g. watermelon-registry: registry.json lists items, source under src/; ask for its path). Copy only needed files and their npm deps. Skiper UI: free components only (`npx shadcn add @skiper-ui/<name>`). Style ideas: styles.refero.design, see refs.md.

## Photos
One Haiku agent runs the user's photo script `photo.mjs` if they have one (keys in .env beside it, never print them); otherwise ask the user for photos. No paid image services. Policy: styles.md, Photos policy.
- Real photos (people, team, product, real places, interiors): `photo.mjs search "query" public/img/name.webp` (Unsplash; credit to credits.md). Never invent brand imagery.
- Atmosphere, backgrounds, textures, abstract, illustrations: `photo.mjs gen "prompt" public/img/name.webp` (Cloudflare FLUX schnell, free daily quota; HTTP 429 = limit: switch to search or stop).
- ~10 images per site; reuse the same lighting/colour words in gen prompts (from the concept sentence). `npm i sharp` once if WebP conversion warns.
- Never generate fake people, testimonials or brand logos. Set alt, width/height, lazy-load below the fold. Read any third-party download script before running it.

## Finish (UI)
- Run `impeccable audit` and one Sonnet review (ponytail-review); fix what they find.
- Visual check (screenshots allowed here): every section at 390 px via playwright, fix before showing. Say so if skipped.
- Unsplash photos: author + Unsplash links in the footer in every language; delete unused downloads (and their credits.md line).