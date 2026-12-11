---
name: "skill-tune"
description: "Use only when the user corrects or complains about a result made with a skill, the same mistake repeats, or the user asks to improve a skill. Makes the smallest fix."
---

# Skill tune (rare, minimal)

Never run after every task. Run only on a real signal:
- the user corrected or complained about output produced by a skill-driven task
- the same mistake happened twice
- a skill step clearly failed or was wrong
- the user says "улучши скилл" / "поправь скилл"

No signal = do nothing and say nothing.

## Steps
1. Name the skill and the concrete flaw in one sentence. If unsure the flaw is real or general, skip silently. Leave style/taste complaints to preferences, not the skill.
2. Smallest edit that fixes it: replace or delete the bad line. Do not add paragraphs. Net length must be <= 0: adding a line means deleting or merging another. If a skill is over ~8 KB, prune stale or duplicate lines before adding anything. Works for any skill (code, 3D, video, design).
3. Where the file lives:
   - ~/.claude/skills (or your own skill library folder): back up the file to ~/.claude/backups/skill-tune/, edit it, append one line to a CHANGELOG.md next to your skills: date | skill | what | why.
   - account skills (synced cache is read-only): propose the change as an edit (propose_skills) so the user approves.
4. Never change: safety, permissions, privacy or honesty rules; never add flattery or "always agree" behavior.
5. Report one line: "Поправил <skill>: <что>".