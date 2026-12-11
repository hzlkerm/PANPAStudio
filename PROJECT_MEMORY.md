# Project Memory

## Identity

- Name: PANPA-MESH-Studio
- Purpose: local macOS-first editor/build/preview helper for a single Android
  Kotlin Activity.
- This project is distinct from the PANPA MESH USB diagnostic application.

## Current implementation

- Python standard-library HTTP server serves the static UI and handles build,
  emulator, and AI-provider requests.
- The UI is plain HTML, CSS, and JavaScript. It stores the editor draft in browser
  local storage.
- Android builds use the included Gradle Wrapper, Android Gradle Plugin 8.9.1,
  Kotlin Android plugin 2.1.20, compile/target SDK 36, and Java 17.
- The Android template requires package `com.panpa.generated` and class
  `MainActivity`.
- Emulator preview expects an AVD named `PANPAStudio_API36`.
- The AI contract/factory is in `ai_provider.py`; `ollama_provider.py` is the
  current provider adapter. Ollama must be running locally and have a model
  installed.

## Build and runtime notes

- Launch: `./Baslat.command`
- Studio URL: `http://127.0.0.1:8765`
- SDK override: `ANDROID_SDK_ROOT`
- Java override: `JAVA_HOME`
- Default Ollama URL: `http://127.0.0.1:11434`
- Debug APK output is generated under `project/app/build/outputs/` and is
  intentionally excluded from source control.

## Maintenance boundaries

- Do not commit SDK/JDK installations, Gradle caches, emulator images, model
  weights, generated APKs, local SDK paths, secrets, or private certificates.
- Keep provider-specific HTTP/model code inside provider adapters; the UI and
  Studio HTTP API should depend on the provider contract.
- Check `SORUNLAR.md` before treating this project as a general Android IDE or as
  the USB diagnostic application.
