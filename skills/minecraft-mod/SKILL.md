---
name: minecraft-mod
description: Use for building a Minecraft mod: world and gameplay features, custom GUIs, blocks, items, entities, loader setup (Fabric, Forge, NeoForge) (майнкрафт мод, GUI, блоки, предметы).
---
# Minecraft mod
- First pin down: Minecraft version, loader (Fabric/Forge/NeoForge) and mappings. APIs differ a lot between them; never mix.
- Start from the official template for that loader and keep the project structure standard.
- Build in small playable steps: one feature, run the client, check it, then the next. Give the exact run command (e.g. gradle runClient).
- Custom GUIs: separate the screen (client) from the menu/container (server logic); say which side each class lives on.
- When a crash happens, ask for the log or crash report and read the first "Caused by".
- Content ideas: give a short list with one concrete mechanic each, not essays.
