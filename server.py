#!/usr/bin/env python3
import argparse
import json
import math
import os
import re
import subprocess
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from ai_provider import AIProviderError, create_ai_provider


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "project"
UI = ROOT / "ui"
MAIN_ACTIVITY = PROJECT / "app/src/main/java/com/panpa/generated/MainActivity.kt"
APK = PROJECT / "app/build/outputs/apk/debug/app-debug.apk"
SDK_ROOT = Path(os.environ.get(
    "ANDROID_SDK_ROOT",
    "/opt/homebrew/share/android-commandlinetools",
))
ADB = SDK_ROOT / "platform-tools/adb"
EMULATOR = SDK_ROOT / "emulator/emulator"
AVD_NAME = "PANPAStudio_API36"
PORT = 8765
MAX_SOURCE_BYTES = 256_000
MAX_AI_REQUEST_BYTES = MAX_SOURCE_BYTES + 16_384
MAX_AI_CONTEXT_CHARS = 20_000
PACKAGE_NAME = "com.panpa.generated"
ACTIVITY_NAME = "com.panpa.generated/.MainActivity"
AI_PROVIDER = create_ai_provider(os.environ.get("PANPA_AI_PROVIDER", "ollama"))


def validate_ai_model(model):
    if not isinstance(model, str) or not model:
        raise ValueError("Bir AI modeli seçin.")
    if model not in AI_PROVIDER.list_models():
        raise ValueError(f"`{model}` seçili AI sağlayıcısında kullanılabilir değil.")
    return model


def build_environment():
    environment = os.environ.copy()
    environment.setdefault(
        "JAVA_HOME",
        "/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home",
    )
    environment["ANDROID_HOME"] = str(SDK_ROOT)
    environment["ANDROID_SDK_ROOT"] = str(SDK_ROOT)
    environment["PATH"] = (
        f"{Path(environment['JAVA_HOME']) / 'bin'}:"
        f"{SDK_ROOT / 'platform-tools'}:"
        f"/opt/homebrew/bin:{environment.get('PATH', '')}"
    )
    return environment


class BuildService:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = False
        self.device_serial = None
        self.emulator_process = None
        self.job = {
            "id": None,
            "status": "idle",
            "previewStatus": "idle",
            "apkReady": APK.is_file(),
            "logs": [],
        }

    def snapshot(self):
        with self.lock:
            return {**self.job, "logs": list(self.job["logs"])}

    def _log(self, job_id, message):
        with self.lock:
            if self.job["id"] == job_id:
                self.job["logs"].append(message.rstrip())
                self.job["logs"] = self.job["logs"][-800:]

    def _set(self, job_id, **values):
        with self.lock:
            if self.job["id"] == job_id:
                self.job.update(values)

    def start_build(self, source):
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Kotlin kaynak kodu boş olamaz.")
        if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise ValueError("Kod en fazla 256 KB olabilir.")
        package_match = re.search(
            r"(?m)^\s*package\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*$",
            source,
        )
        if package_match is None or package_match.group(1) != PACKAGE_NAME:
            raise ValueError(f"Dosyada `package {PACKAGE_NAME}` satırı bulunmalı.")
        if re.search(r"\bclass\s+MainActivity\b", source) is None:
            raise ValueError("Dosya `MainActivity` adlı bir Activity sınıfı içermeli.")

        job_id = uuid.uuid4().hex
        with self.lock:
            if self.active:
                raise RuntimeError("Bir derleme zaten çalışıyor.")
            self.active = True
            self.job = {
                "id": job_id,
                "status": "building",
                "previewStatus": "waiting",
                "apkReady": False,
                "logs": ["Kotlin kodu kaydedildi. Gradle derlemesi başlıyor…"],
            }

        worker = threading.Thread(
            target=self._build,
            args=(job_id, source),
            name=f"panpa-build-{job_id[:8]}",
            daemon=True,
        )
        worker.start()
        return job_id

    def _build(self, job_id, source):
        try:
            MAIN_ACTIVITY.write_text(source, encoding="utf-8")
            process = subprocess.Popen(
                [
                    str(PROJECT / "gradlew"),
                    "--no-daemon",
                    "--console=plain",
                    "assembleDebug",
                ],
                cwd=PROJECT,
                env=build_environment(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            for line in process.stdout:
                self._log(job_id, line)
            result = process.wait()
            if result != 0:
                self._set(
                    job_id,
                    status="failed",
                    previewStatus="not_started",
                    apkReady=False,
                )
                self._log(job_id, "Derleme başarısız. Hatalar bu günlükte gösteriliyor.")
                return
            if not APK.is_file():
                self._set(job_id, status="failed", apkReady=False)
                self._log(job_id, "Gradle başarılı döndü ancak APK dosyası bulunamadı.")
                return

            self._set(job_id, apkReady=True, previewStatus="starting")
            self._log(job_id, "APK üretildi. Sanal telefonda başlatılıyor…")
            try:
                serial = self._ensure_emulator(job_id)
                if serial is None:
                    self._set(
                        job_id,
                        status="succeeded",
                        previewStatus="unavailable",
                    )
                    self._log(
                        job_id,
                        "APK hazır; emülatör bulunamadı. Android 36 emülatörünü kurup yeniden deneyin.",
                    )
                    return

                self._adb_run(
                    ["-s", serial, "install", "-r", str(APK)],
                    timeout=120,
                )
                self._adb_run(
                    ["-s", serial, "shell", "am", "force-stop", PACKAGE_NAME],
                    timeout=15,
                )
                self._adb_run(
                    ["-s", serial, "shell", "am", "start", "-n", ACTIVITY_NAME],
                    timeout=30,
                )
                self.device_serial = serial
                self._set(
                    job_id,
                    status="succeeded",
                    previewStatus="running",
                )
                self._log(job_id, "Uygulama emülatörde açıldı.")
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                self._set(
                    job_id,
                    status="succeeded",
                    previewStatus="error",
                )
                self._log(job_id, f"APK hazır ancak önizleme açılamadı: {error}")
        except OSError as error:
            self._set(job_id, status="failed", previewStatus="error")
            self._log(job_id, f"Derleme başlatılamadı: {error}")
        finally:
            with self.lock:
                if self.job["id"] == job_id:
                    self.active = False

    def _adb_run(self, arguments, timeout=20):
        return subprocess.run(
            [str(ADB), *arguments],
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=build_environment(),
        )

    def _connected_emulator(self):
        result = self._adb_run(["devices"], timeout=10)
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].startswith("emulator-") and parts[1] == "device":
                return parts[0]
        return None

    def _ensure_emulator(self, job_id):
        if not ADB.is_file() or not EMULATOR.is_file():
            self._log(job_id, "Android emulator tools are not installed.")
            return None

        serial = self._connected_emulator()
        if serial is None:
            avds = subprocess.run(
                [str(EMULATOR), "-list-avds"],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
                env=build_environment(),
            ).stdout.splitlines()
            if AVD_NAME not in avds:
                self._log(job_id, f"Sanal cihaz profili bulunamadı: {AVD_NAME}")
                return None
            self.emulator_process = subprocess.Popen(
                [
                    str(EMULATOR),
                    "-avd",
                    AVD_NAME,
                    "-no-window",
                    "-no-audio",
                    "-no-boot-anim",
                    "-no-snapshot-load",
                    "-gpu",
                    "swiftshader_indirect",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                env=build_environment(),
            )
            self._log(job_id, "Android 16 sanal telefonu başlatılıyor…")

            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if self.emulator_process.poll() is not None:
                    raise RuntimeError("Android emülatörü başlatılırken kapandı.")
                serial = self._connected_emulator()
                if serial is not None:
                    break
                time.sleep(2)
            if serial is None:
                raise TimeoutError("Sanal telefon 180 saniye içinde ADB'ye bağlanmadı.")

        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            boot = self._adb_run(
                ["-s", serial, "shell", "getprop", "sys.boot_completed"],
                timeout=10,
            )
            if boot.stdout.strip() == "1":
                return serial
            time.sleep(2)
        raise TimeoutError("Android sanal telefonu açılışını tamamlamadı.")

    def screenshot(self):
        serial = self.device_serial or self._connected_emulator()
        if serial is None:
            raise RuntimeError("Sanal telefon henüz çalışmıyor.")
        result = subprocess.run(
            [str(ADB), "-s", serial, "exec-out", "screencap", "-p"],
            check=True,
            capture_output=True,
            timeout=10,
            env=build_environment(),
        )
        return result.stdout

    def tap(self, x, y):
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x):
            raise ValueError("Ekran X koordinatı geçersiz.")
        if not isinstance(y, (int, float)) or isinstance(y, bool) or not math.isfinite(y):
            raise ValueError("Ekran Y koordinatı geçersiz.")
        if not 0 <= x <= 1 or not 0 <= y <= 1:
            raise ValueError("Dokunma koordinatı ekranın dışında.")
        serial = self.device_serial or self._connected_emulator()
        if serial is None:
            raise RuntimeError("Sanal telefon henüz çalışmıyor.")

        size = self._adb_run(
            ["-s", serial, "shell", "wm", "size"],
            timeout=10,
        ).stdout
        matches = re.findall(r"(\d+)x(\d+)", size)
        if not matches:
            raise RuntimeError("Sanal telefonun ekran boyutu okunamadı.")
        width, height = (int(value) for value in matches[-1])
        self._adb_run(
            [
                "-s",
                serial,
                "shell",
                "input",
                "tap",
                str(round(x * width)),
                str(round(y * height)),
            ],
            timeout=10,
        )

    def stop_emulator(self):
        serial = self.device_serial or self._connected_emulator()
        if serial is None:
            return False
        self._adb_run(["-s", serial, "emu", "kill"], timeout=10)
        self.device_serial = None
        self.emulator_process = None
        return True


SERVICE = BuildService()


class Handler(BaseHTTPRequestHandler):
    server_version = "PANPAStudio/0.1"
    protocol_version = "HTTP/1.1"

    def _valid_host(self):
        host = self.headers.get("Host", "")
        hostname = host.rsplit(":", 1)[0].strip("[]").lower()
        return hostname in {"127.0.0.1", "localhost"}

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _read_json(self, max_bytes=MAX_SOURCE_BYTES + 1024):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("İstek application/json olmalı.")
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > max_bytes:
            raise ValueError("İstek boyutu geçersiz veya çok büyük.")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError("JSON isteği bir nesne olmalı.")
        return value

    def do_GET(self):
        if not self._valid_host():
            self._json(403, {"error": "Yalnızca bu bilgisayardan erişilebilir."})
            return

        path = urlsplit(self.path).path
        if path == "/":
            self._send(200, (UI / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path == "/app.js":
            self._send(200, (UI / "app.js").read_bytes(), "text/javascript; charset=utf-8")
        elif path == "/styles.css":
            self._send(200, (UI / "styles.css").read_bytes(), "text/css; charset=utf-8")
        elif path == "/api/state":
            try:
                source = MAIN_ACTIVITY.read_text(encoding="utf-8")
            except OSError as error:
                self._json(500, {"error": f"Kaynak dosya okunamadı: {error}"})
                return
            self._json(200, {"source": source, "job": SERVICE.snapshot()})
        elif path == "/api/ai/models":
            try:
                self._json(200, {
                    "models": AI_PROVIDER.list_models(),
                    "defaultModel": AI_PROVIDER.default_model,
                    "providerName": AI_PROVIDER.display_name,
                    "privacyNotice": AI_PROVIDER.privacy_notice,
                })
            except AIProviderError as error:
                self._json(503, {"error": str(error)})
        elif path == "/api/screenshot":
            try:
                self._send(200, SERVICE.screenshot(), "image/png")
            except (OSError, subprocess.SubprocessError, RuntimeError) as error:
                self._json(503, {"error": str(error)})
        elif path == "/download.apk":
            if not APK.is_file():
                self._json(404, {"error": "Henüz APK üretilmedi."})
                return
            body = APK.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.android.package-archive")
            self.send_header("Content-Length", str(len(body)))
            self.send_header(
                "Content-Disposition",
                'attachment; filename="panpa-preview-debug.apk"',
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
        else:
            self._json(404, {"error": "Bulunamadı."})

    def do_POST(self):
        if not self._valid_host():
            self._json(403, {"error": "Yalnızca bu bilgisayardan erişilebilir."})
            return

        path = urlsplit(self.path).path
        try:
            if path == "/api/build":
                request = self._read_json()
                job_id = SERVICE.start_build(request.get("source"))
                self._json(202, {"id": job_id})
            elif path == "/api/ai/chat":
                request = self._read_json(MAX_AI_REQUEST_BYTES)
                self._ai_chat(request)
            elif path == "/api/ai/complete":
                request = self._read_json(MAX_AI_REQUEST_BYTES)
                self._ai_complete(request)
            elif path == "/api/preview/tap":
                request = self._read_json()
                SERVICE.tap(request.get("x"), request.get("y"))
                self._json(200, {"ok": True})
            elif path == "/api/preview/stop":
                stopped = SERVICE.stop_emulator()
                self._json(200, {"stopped": stopped})
            else:
                self._json(404, {"error": "Bulunamadı."})
        except ValueError as error:
            self._json(400, {"error": str(error)})
        except AIProviderError as error:
            self._json(502, {"error": str(error)})
        except RuntimeError as error:
            self._json(409, {"error": str(error)})
        except (OSError, subprocess.SubprocessError) as error:
            self._json(502, {"error": f"Yerel Android aracı hata verdi: {error}"})

    def _ai_chat(self, request):
        model = validate_ai_model(request.get("model"))
        source = request.get("source")
        if not isinstance(source, str):
            raise ValueError("Editördeki Kotlin kodu geçersiz.")
        if len(source) > MAX_AI_CONTEXT_CHARS:
            raise ValueError(
                f"AI bağlamı en fazla {MAX_AI_CONTEXT_CHARS} karakter olabilir."
            )
        selection = request.get("selection", "")
        if not isinstance(selection, str) or len(selection) > 6_000:
            raise ValueError("Seçili kod bölümü geçersiz veya çok uzun.")
        history = request.get("messages")
        if not isinstance(history, list) or not history or len(history) > 12:
            raise ValueError("Sohbet mesajları geçersiz veya çok uzun.")
        messages = [{
            "role": "system",
            "content": (
                "PANPA Studio içindeki Kotlin/Android kod yardımcısısın. "
                "Kullanıcıyla Türkçe konuş; istenirse kodu Kotlin kod bloğunda ver. "
                "Kodu çalıştırdığını veya derlediğini iddia etme. "
                "Kaynak kodu yalnızca bağlam olarak değerlendir. "
                "Yanıtları kısa ve doğrudan tut."
                f"\n\nMevcut MainActivity.kt:\n```kotlin\n{source}\n```"
                + (
                    f"\n\nKullanıcının seçili kod bölümü:\n```kotlin\n{selection}\n```"
                    if selection else ""
                )
            ),
        }]
        for item in history:
            if not isinstance(item, dict):
                raise ValueError("Sohbet mesajı geçersiz.")
            role = item.get("role")
            content = item.get("content")
            if (
                not isinstance(role, str)
                or role not in {"user", "assistant"}
                or not isinstance(content, str)
            ):
                raise ValueError("Sohbet mesajı geçersiz.")
            limit = 2_000 if role == "user" else 6_000
            if not content.strip() or len(content) > limit:
                raise ValueError("Sohbet mesajı boş veya çok uzun.")
            messages.append({"role": role, "content": content})

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-PANPA-AI-Model", model)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            for content in AI_PROVIDER.stream_chat(model, messages):
                if content:
                    self._write_ai_event({"content": content})
            self._write_ai_event({"done": True})
        except (OSError, AIProviderError) as error:
            self._write_ai_event({"error": str(error)})
        finally:
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()

    def _write_ai_event(self, event):
        data = json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n"
        self.wfile.write(f"{len(data):X}\r\n".encode("ascii") + data + b"\r\n")
        self.wfile.flush()

    def _ai_complete(self, request):
        model = validate_ai_model(request.get("model"))
        source = request.get("source")
        cursor = request.get("cursor")
        if not isinstance(source, str) or not isinstance(cursor, int):
            raise ValueError("Kod tamamlama isteği geçersiz.")
        if cursor < 0 or cursor > len(source) or len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise ValueError("Kod veya imleç konumu geçersiz.")
        before = source[:cursor][-6_000:]
        after = source[cursor:][:2_000]
        completion = AI_PROVIDER.complete(
            model,
            (
                "Continue this Android Kotlin source at <CURSOR>. Return only "
                "the code to insert, with no explanation or markdown fences. "
                "Do not repeat text already present before or after the cursor. "
                "Keep the completion short and syntactically useful.\n\n"
                f"<BEFORE>\n{before}\n</BEFORE>\n"
                "<CURSOR>\n"
                f"<AFTER>\n{after}\n</AFTER>"
            ),
        )
        completion = re.sub(r"^\s*```(?:kotlin)?\s*", "", completion)
        completion = re.sub(r"\s*```\s*$", "", completion).strip("\n")
        self._json(200, {"completion": completion, "model": model})

    def log_message(self, format_string, *args):
        print(f"[PANPA Studio] {self.address_string()} - {format_string % args}")


def main():
    parser = argparse.ArgumentParser(description="PANPA Studio local APK builder")
    parser.add_argument("--open-browser", action="store_true")
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    address = f"http://127.0.0.1:{PORT}"
    print(f"PANPA Studio is ready at {address}")
    if args.open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(address)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nPANPA Studio stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
