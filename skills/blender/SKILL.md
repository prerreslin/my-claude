---
name: blender
description: Use for Blender work: modeling, materials/shaders, geometry nodes, rigging, animation, rendering, and bpy Python scripts (блендер, моделирование, шейдеры, анимация).
---
# Blender
- First find out the Blender version (4.x vs 3.x differ in API and UI). Ask only if it changes the answer.
- For UI tasks give exact steps with menu paths and hotkeys, shortest route first. No theory unless asked.
- For automation write a bpy script that runs as-is in the Scripting tab: import bpy at the top, work on explicit objects (not "whatever is selected") unless the task says so, and make it re-runnable without duplicating objects.
- Prefer non-destructive methods (modifiers, geometry nodes, collections) over applying changes early.
- Mention units and scale when they matter (export to games/Minecraft tools needs sane scale and applied transforms).
- When something fails, ask for the exact error text from the System Console, then fix that.
