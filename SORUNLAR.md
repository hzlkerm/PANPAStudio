# Known Issues and Release Notes

## Current limitations

- The editor handles one complete `MainActivity.kt` only. The package must be
  `com.panpa.generated`, and the class must be named `MainActivity`.
- The UI cannot edit the Android manifest, Gradle files, dependencies, resources,
  or additional Kotlin files.
- The editor uses a textarea and lightweight syntax coloring. It does not provide
  Kotlin Language Server diagnostics, semantic completion, or IDE refactorings.
- Emulator preview expects an Android 36 AVD named `PANPAStudio_API36`. APK
  compilation can succeed even when preview tools or that AVD are unavailable.
- A first build may need network access to download Gradle and Android build
  dependencies.
- AI results may be incorrect. Chat output is informational; inline suggestions
  must be accepted explicitly. Chat context is limited to 20,000 characters and
  selected code to 6,000 characters.
- Only the Ollama provider is currently implemented. Additional providers must
  implement the interface and be registered in the factory.
- `Baslat.command` and default SDK/JDK locations are macOS/Homebrew-oriented.
  Other installations may need `JAVA_HOME` and `ANDROID_SDK_ROOT` configured
  before launch.
- The Android template in this repository is a preview app, not the separate
  PANPA MESH USB diagnostic application.

## Before public release

- No project `LICENSE` file existed in the reviewed source. Decide on a license
  and add it before publishing if reuse is intended.
- Confirm the intended public repository owner/name and review all documentation,
  especially the model variant and privacy notes.
- Test the setup on a clean macOS account that does not already have Gradle,
  Android SDK components, or model weights cached.
- Confirm the selected Android 36 system image and AVD instructions for the
  supported Mac architecture.

## Security review performed for this package

- Scanned text files and filenames for common API-key, token, private-key,
  certificate, `.env`, and credential patterns. No recognized matches were found.
- No secret values are included in this report.
- Build outputs, Gradle/Kotlin caches, Python bytecode, `.DS_Store`, and local SDK
  path files are excluded from the publication package.
