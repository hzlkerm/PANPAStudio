# PANPA-MESH-Studio

PANPA-MESH-Studio is a local, macOS-first helper for editing one Kotlin
`MainActivity.kt`, building a debug APK, and previewing it in an Android emulator.
It also has a provider-based local AI assistant for code questions and suggestions.

> **Scope:** This repository contains the Studio and its simple Android preview
> template. The template is not the PANPA MESH USB diagnostic app and does not
> implement USB Host discovery, adapter-driver detection, or Wi-Fi interface checks.

## Features

- Edit, import, and download a single Kotlin `MainActivity.kt`.
- Build a debug APK with the included Gradle Wrapper.
- Install and launch the APK in an Android emulator, refresh its screenshot, and
  forward clicks to the emulator.
- Ask the configured AI provider about the current source, or request inline
  completion. Suggestions are not applied without user acceptance.
- Keep the Studio HTTP server bound to `127.0.0.1`.

## Requirements

- macOS with Python 3.10 or later.
- JDK 17.
- Android SDK Platform 36, Android build tools, Platform Tools (`adb`), and the
  Android Emulator.
- An Android 36 virtual device named `PANPAStudio_API36` for emulator preview.
- Optional AI: Ollama running locally with at least one model installed.

The Gradle Wrapper downloads Gradle and Android build dependencies when they are
not already available, so the first build may need internet access. SDK and JDK
installations are not bundled in this repository.

## Install and run

1. Install Python 3.10+, JDK 17, and Android SDK components listed above.
2. Set `ANDROID_SDK_ROOT` to the SDK location if it is not at the Studio default.
   Set `JAVA_HOME` if JDK 17 is not discoverable through the included macOS
   Homebrew paths.
3. Create an Android 36 AVD named exactly `PANPAStudio_API36`.
4. Python dependencies are standard-library-only. `requirements.txt` is provided
   for tooling that expects a requirements file; there are no packages to install.
5. For AI, start Ollama and install a model, for example:

   ```sh
   ollama pull huihui_ai/qwen2.5-coder-abliterate:7b
   ```

   This is a modified community Qwen2.5-Coder variant, not an unmodified upstream
   Qwen release. Other installed Ollama models can be selected in the AI panel.
6. Start Studio by double-clicking `Baslat.command`, or from Terminal:

   ```sh
   cd PANPA-MESH-Studio
   ./Baslat.command
   ```

7. Open `http://127.0.0.1:8765` if the browser does not open automatically.
8. Paste a complete Kotlin file with `package com.panpa.generated` and a
   `MainActivity` class, then choose **Derle ve önizle**. Use **APK indir** to
   download the debug build.

Stop Studio with `Ctrl+C` in its Terminal window. The emulator can be stopped with
the power button in the preview panel.

## AI provider and privacy

The editor uses the provider-neutral interface in
[`ai_provider.py`](./ai_provider.py). The current adapter is
[`ollama_provider.py`](./ollama_provider.py), which sends model requests only to
`127.0.0.1:11434`. The AI panel displays the active provider's privacy notice.
AI context is sent to whichever provider is configured; review that notice before
using a future remote provider.

The current provider can be selected with `PANPA_AI_PROVIDER=ollama`. No API keys
or `.env` file are required for the local Ollama adapter.

## Project structure

```text
.
├── ai_provider.py
├── ollama_provider.py
├── server.py
├── ui/
└── project/
    ├── app/
    ├── gradle/wrapper/
    └── gradlew
```

See [`ARCHITECTURE.md`](./ARCHITECTURE.md), [`PROJECT_MEMORY.md`](./PROJECT_MEMORY.md),
[`CHANGELOG.md`](./CHANGELOG.md), and [`SORUNLAR.md`](./SORUNLAR.md) for additional
details and known limitations.

## License

No project license was present in the source tree. Choose and add a license before
publishing if you intend to grant reuse rights. The included Gradle Wrapper files
retain their upstream Apache-2.0 notices.
