# Architecture

## Overview

```text
Browser UI (ui/)
    │ same-origin HTTP, localhost only
    ▼
server.py ─────────────── Gradle Wrapper ── Android SDK
    │                            │
    │                            └── debug APK ── adb ── Android 36 AVD
    │
    └── AIProvider contract (ai_provider.py)
             │
             └── Ollama adapter (ollama_provider.py) ── 127.0.0.1:11434
```

## Components

### Browser UI

- `ui/index.html` defines the editor, optional AI panel, emulator preview, and
  build log.
- `ui/app.js` handles editor state, local draft storage, API calls, streamed AI
  chat, inline completion, and emulator screenshot refresh/click forwarding.
- `ui/styles.css` provides the responsive layout and visual styling.
- The editor is a single-file textarea with lightweight syntax coloring; it is
  not Monaco or a full language-server-backed IDE.

### Local HTTP server

`server.py` uses Python's `ThreadingHTTPServer`, bound to `127.0.0.1:8765`.
`BuildService` validates and writes the submitted Activity source, runs
`assembleDebug`, and manages ADB/emulator preview state.

Relevant routes:

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Serve the Studio UI |
| GET | `/api/state` | Return source and build/preview state |
| GET | `/api/screenshot` | Capture the running emulator display |
| GET | `/api/ai/models` | List models and active-provider metadata |
| GET | `/download.apk` | Download the generated debug APK |
| POST | `/api/build` | Validate source and start a Gradle build |
| POST | `/api/ai/chat` | Stream a provider chat response |
| POST | `/api/ai/complete` | Request a code completion |
| POST | `/api/preview/tap` | Forward normalized coordinates to ADB |
| POST | `/api/preview/stop` | Stop the emulator |

### Android build and preview

The Android project is under `project/`. The builder accepts one complete
`MainActivity.kt` with package `com.panpa.generated` and class `MainActivity`.
It invokes the Gradle Wrapper, creates a debug APK, and optionally installs and
launches it on the named Android 36 AVD. Preview is a real emulator screenshot,
not a design-time layout renderer.

### AI provider boundary

`ai_provider.py` defines the provider contract (`list_models`, `stream_chat`,
`complete`) and provider factory. `ollama_provider.py` implements that contract
with Ollama's local API. The server and browser use generic model/response fields;
provider display name and privacy notice come from the provider. A new provider
can be added by implementing the contract and registering it in the factory,
without putting model-specific behavior in the editor.

## Data and trust boundaries

- The Studio HTTP service listens on loopback and rejects non-local Host values.
- Editor drafts are stored in browser local storage.
- Build source is written to the local Android project before Gradle runs.
- AI context is sent to the configured provider. The current Ollama adapter
  targets loopback only; its privacy notice is returned to the UI.
- Build and AI operations are separate. AI output is not applied automatically;
  inline completions require explicit acceptance.
- Generated build artifacts, SDK/JDK installations, emulator images, and model
  weights are not part of the repository.
