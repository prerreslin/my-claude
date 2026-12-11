---
name: java-gradle
description: Use for Java and Gradle problems: JDK versions, build failures, dependencies, wrapper, IDE import issues, mod toolchains (java, gradle, jdk, сборка).
---
# Java and Gradle
- Check the JDK version first; many failures are a JDK/Gradle/plugin mismatch. Use the Gradle wrapper (`gradlew`), not a global Gradle.
- For a build error, read the first real error line, not the final summary; ask for `--stacktrace` only if needed.
- Fix dependency conflicts by finding the version that is actually resolved, then pin or exclude deliberately.
- After changes: `gradlew clean build` (or the project's task) and report the result.
- Windows: use `gradlew.bat`, watch for long paths and spaces in paths.
