const editor = document.querySelector("#code-editor");
const lineNumbers = document.querySelector("#line-numbers");
const syntaxLayer = document.querySelector("#syntax-layer");
const syntaxCode = document.querySelector("#syntax-code");
const consoleOutput = document.querySelector("#console-output");
const buildButton = document.querySelector("#build-button");
const buildStatus = document.querySelector("#build-status");
const downloadButton = document.querySelector("#download-apk");
const previewStatus = document.querySelector("#preview-status");
const previewImage = document.querySelector("#phone-screen");
const previewPlaceholder = document.querySelector("#preview-placeholder");
const filePicker = document.querySelector("#file-picker");
const workspace = document.querySelector(".workspace");
const aiToggle = document.querySelector("#ai-toggle");
const aiPanel = document.querySelector("#ai-panel");
const aiModel = document.querySelector("#ai-model");
const aiMessagesNode = document.querySelector("#ai-messages");
const aiInput = document.querySelector("#ai-input");
const aiSend = document.querySelector("#ai-send");
const aiStatus = document.querySelector("#ai-status");
const completionPreview = document.querySelector("#completion-preview");
const completionText = document.querySelector("#completion-text");
const completionStatus = document.querySelector("#completion-status");
const completionTrigger = document.querySelector("#completion-trigger");
let pollTimer = null;
let screenshotTimer = null;
let lastJobId = null;
let objectUrl = null;
let aiHistory = [];
let aiModelsPromise = null;
let completionTimer = null;
let completionRequestId = 0;
let completionPending = false;
let completionQueued = false;
let completionSuggestion = "";

const starterCode = `package com.panpa.generated

import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val screen = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(32, 32, 32, 32)
            setBackgroundColor(Color.rgb(18, 24, 38))
        }

        val title = TextView(this).apply {
            text = "Merhaba, PANPA!"
            textSize = 26f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
        }
        screen.addView(title)

        val button = Button(this).apply {
            text = "İlk butonum"
            setOnClickListener { title.text = "Çalışıyor! 🎉" }
        }
        screen.addView(button)

        setContentView(screen)
    }
}
`;

function updateEditorMeta() {
  const lines = editor.value.split("\n").length;
  lineNumbers.textContent = Array.from({ length: lines }, (_, index) => index + 1).join("\n");
  renderSyntax();
  document.querySelector("#code-size").textContent =
    `UTF-8 · ${lines} satır · ${new Blob([editor.value]).size} bayt`;
  updateCursor();
  localStorage.setItem("panpa-studio-source", editor.value);
  document.querySelector("#save-state").textContent = "Kaydedildi";
}

function escapeHtml(text) {
  return text.replace(/[&<>]/g, character => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
  })[character]);
}

function renderSyntax() {
  const keywords = new Set([
    "package", "import", "class", "object", "interface", "fun", "val", "var",
    "override", "private", "public", "protected", "internal", "const", "lateinit",
    "if", "else", "when", "return", "for", "in", "try", "catch", "true", "false",
    "null", "this", "super", "is", "as",
  ]);
  const types = new Set([
    "Activity", "Bundle", "String", "Int", "Long", "Boolean", "TextView", "Button",
    "LinearLayout", "Color", "Gravity",
  ]);
  const tokens = /(\/\/[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b[A-Za-z_]\w*\b|\b\d+(?:\.\d+)?[fFlL]?\b)/g;
  let html = "";
  let cursor = 0;
  for (const match of editor.value.matchAll(tokens)) {
    html += escapeHtml(editor.value.slice(cursor, match.index));
    const token = match[0];
    const safe = escapeHtml(token);
    if (token.startsWith("//")) html += `<span class="token-comment">${safe}</span>`;
    else if (token.startsWith('"') || token.startsWith("'")) html += `<span class="token-string">${safe}</span>`;
    else if (keywords.has(token)) html += `<span class="token-keyword">${safe}</span>`;
    else if (types.has(token)) html += `<span class="token-type">${safe}</span>`;
    else if (/^\d/.test(token)) html += `<span class="token-number">${safe}</span>`;
    else html += safe;
    cursor = match.index + token.length;
  }
  html += escapeHtml(editor.value.slice(cursor));
  syntaxCode.innerHTML = html;
}

function updateCursor() {
  const before = editor.value.slice(0, editor.selectionStart);
  const line = before.split("\n").length;
  const column = before.length - before.lastIndexOf("\n");
  document.querySelector("#cursor-position").textContent = `Ln ${line}, Col ${column}`;
}

function syncScroll() {
  lineNumbers.scrollTop = editor.scrollTop;
  syntaxLayer.scrollTop = editor.scrollTop;
  syntaxLayer.scrollLeft = editor.scrollLeft;
}

function appendLog(lines) {
  consoleOutput.replaceChildren();
  lines.forEach((line, index) => {
    const node = document.createElement("span");
    node.textContent = `${line}${index === lines.length - 1 ? "" : "\n"}`;
    if (/failed|error|exception|hata|başarısız/i.test(line)) node.className = "log-error";
    else if (/BUILD SUCCESSFUL|APK üretildi|başlatıldı|açıldı/i.test(line)) node.className = "log-success";
    consoleOutput.appendChild(node);
  });
  document.querySelector("#log-count").textContent = String(lines.length);
  consoleOutput.scrollTop = consoleOutput.scrollHeight;
}

async function requestJson(path, options = {}) {
  const response = await fetch(path, {
    cache: "no-store",
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `İstek başarısız (${response.status})`);
  return result;
}

async function streamAiResponse(payload, onContent) {
  const response = await fetch("/api/ai/chat", {
    method: "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const result = await response.json();
    throw new Error(result.error || `İstek başarısız (${response.status})`);
  }
  if (!response.body) throw new Error("Tarayıcı yanıt akışını desteklemiyor.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let reply = "";
  const readEvent = line => {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.error) throw new Error(event.error);
    if (typeof event.content === "string") {
      reply += event.content;
      onContent(reply);
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const lines = buffer.split("\n");
    buffer = lines.pop();
    lines.forEach(readEvent);
    if (done) break;
  }
  readEvent(buffer);
  if (!reply.trim()) throw new Error("AI sağlayıcısı boş bir yanıt döndürdü.");
  return reply;
}

function addAiMessage(role, text, extraClass = "") {
  const message = document.createElement("div");
  message.className = `ai-message ai-${role} ${extraClass}`.trim();
  message.textContent = text;
  aiMessagesNode.appendChild(message);
  aiMessagesNode.scrollTop = aiMessagesNode.scrollHeight;
  return message;
}

async function loadAiModels() {
  if (aiModelsPromise) return aiModelsPromise;
  aiModelsPromise = requestJson("/api/ai/models")
    .then(result => {
      aiModel.replaceChildren();
      result.models.forEach(model => {
        const option = document.createElement("option");
        option.value = model;
        option.textContent = model;
        aiModel.appendChild(option);
      });
      if (!result.models.length) throw new Error("AI sağlayıcısında yüklü model bulunamadı.");
      const savedModel = localStorage.getItem("panpa-studio-ai-model");
      aiModel.value = result.models.includes(savedModel)
        ? savedModel
        : result.models.includes(result.defaultModel)
          ? result.defaultModel
          : result.models[0];
      aiModel.disabled = false;
      document.querySelector("#ai-provider-name").textContent = result.providerName;
      document.querySelector("#ai-privacy-notice").textContent = result.privacyNotice;
      document.querySelector("#ai-provider-dot").classList.add("ready");
      aiStatus.textContent = "AI modeli hazır.";
      return true;
    })
    .catch(error => {
      aiModelsPromise = null;
      aiModel.replaceChildren(new Option("AI sağlayıcısına bağlanılamadı", ""));
      aiModel.disabled = true;
      document.querySelector("#ai-provider-dot").classList.remove("ready");
      aiStatus.textContent = error.message;
      return false;
    });
  return aiModelsPromise;
}

async function sendAiPrompt(prompt) {
  const text = prompt.trim();
  if (!text || aiSend.disabled) return;
  if (!(await loadAiModels())) return;
  const source = editor.value;
  if (source.length > 20000) {
    aiStatus.textContent = "AI bağlamı en fazla 20.000 karakter olabilir.";
    return;
  }
  const selectedCode = editor.value.slice(editor.selectionStart, editor.selectionEnd);
  if (selectedCode.length > 6000) {
    aiStatus.textContent = "Seçili kod bölümü en fazla 6.000 karakter olabilir.";
    return;
  }
  aiHistory = aiHistory.slice(-10);
  aiHistory.push({ role: "user", content: text });
  addAiMessage("user", text);
  const thinking = addAiMessage("assistant", "AI yanıt hazırlıyor…", "ai-thinking");
  aiSend.disabled = true;
  aiStatus.textContent = "Yerel model yanıtlıyor…";
  try {
    const reply = await streamAiResponse({
        model: aiModel.value,
        source,
        selection: selectedCode,
        messages: aiHistory,
      }, content => {
        thinking.textContent = content;
        aiMessagesNode.scrollTop = aiMessagesNode.scrollHeight;
    });
    thinking.classList.remove("ai-thinking");
    aiHistory.push({ role: "assistant", content: reply });
    aiStatus.textContent = `Yanıtlandı · ${aiModel.value}`;
  } catch (error) {
    thinking.textContent = `Yanıt alınamadı: ${error.message}`;
    thinking.classList.remove("ai-thinking");
    thinking.classList.add("ai-error");
    aiHistory.pop();
    aiStatus.textContent = "İstek başarısız oldu.";
  } finally {
    aiSend.disabled = false;
    aiInput.focus();
  }
}

function showCompletion(text, status = "AI önerisi hazır · eklemek için Tab") {
  completionSuggestion = text;
  completionText.textContent = text || status;
  completionStatus.textContent = status;
  completionPreview.hidden = false;
}

function hideCompletion() {
  completionSuggestion = "";
  completionPreview.hidden = true;
}

function acceptCompletion() {
  if (!completionSuggestion) return;
  const cursor = editor.selectionStart;
  editor.setRangeText(completionSuggestion, cursor, cursor, "end");
  hideCompletion();
  updateEditorMeta();
  editor.focus();
}

function scheduleCompletion() {
  completionRequestId += 1;
  const requestId = completionRequestId;
  clearTimeout(completionTimer);
  hideCompletion();
  if (editor.selectionStart !== editor.selectionEnd) return;
  completionTimer = setTimeout(() => requestCompletion(requestId), 1200);
}

async function requestCompletion(requestId, manual = false) {
  if (completionPending) {
    completionQueued = true;
    return;
  }
  if (editor.selectionStart !== editor.selectionEnd) {
    if (manual) showCompletion("", "Tamamlama için metin seçimini kaldırın.");
    return;
  }
  completionPending = true;
  completionTrigger.disabled = true;
  completionStatus.textContent = "AI kod önerisi hazırlıyor…";
  completionPreview.hidden = !manual;
  try {
    if (!(await loadAiModels())) {
      showCompletion("", "AI sağlayıcısına bağlanılamadı.");
      return;
    }
    if (requestId !== completionRequestId) return;
    const source = editor.value;
    const cursor = editor.selectionStart;
    if (new Blob([source]).size > 256000) {
      showCompletion("", "Kaynak dosya AI isteği için çok büyük.");
      return;
    }
    const result = await requestJson("/api/ai/complete", {
      method: "POST",
      body: JSON.stringify({ model: aiModel.value, source, cursor }),
    });
    if (
      requestId !== completionRequestId ||
      editor.value !== source ||
      editor.selectionStart !== cursor
    ) return;
    if (!result.completion.trim()) {
      if (manual) showCompletion("", "Bu noktada öneri üretilemedi.");
      return;
    }
    showCompletion(result.completion);
  } catch (error) {
    if (requestId === completionRequestId) {
      showCompletion("", `Tamamlama başarısız: ${error.message}`);
    }
  } finally {
    completionPending = false;
    completionTrigger.disabled = false;
    if (completionQueued) {
      completionQueued = false;
      const queuedRequestId = completionRequestId;
      completionTimer = setTimeout(() => requestCompletion(queuedRequestId), 300);
    }
  }
}

function triggerCompletion() {
  clearTimeout(completionTimer);
  completionRequestId += 1;
  requestCompletion(completionRequestId, true);
}

function showPreviewState(state) {
  if (state.previewStatus === "running") {
    previewStatus.classList.add("running");
    previewStatus.lastChild.textContent = " Android 16 · çalışıyor";
    previewPlaceholder.hidden = true;
    previewImage.hidden = false;
    document.querySelector("#device-state").textContent = "Emülatör çalışıyor";
    startScreenshotRefresh();
  } else {
    previewStatus.classList.remove("running");
    previewPlaceholder.hidden = false;
    previewImage.hidden = true;
    if (state.previewStatus === "starting") {
      previewStatus.lastChild.textContent = " Sanal telefon başlatılıyor…";
      document.querySelector("#device-state").textContent = "İlk açılış bir dakika sürebilir";
    } else if (state.previewStatus === "unavailable") {
      previewStatus.lastChild.textContent = " Emülatör profili bulunamadı";
      document.querySelector("#device-state").textContent = "Android emülatör kurulumu gerekli";
    } else if (state.previewStatus === "error") {
      previewStatus.lastChild.textContent = " Önizleme açılamadı";
      document.querySelector("#device-state").textContent = "Derleme günlüğündeki uyarıyı kontrol et";
    } else if (state.status === "succeeded") {
      previewStatus.lastChild.textContent = " APK hazır";
    } else if (state.status === "building") {
      previewStatus.lastChild.textContent = " APK derleniyor…";
    } else {
      previewStatus.lastChild.textContent = " Henüz derlenmedi";
    }
    if (state.previewStatus !== "running") stopScreenshotRefresh();
  }
}

function showJob(state) {
  appendLog(state.logs || []);
  showPreviewState(state);
  buildButton.disabled = state.status === "building" || state.status === "preview_starting";
  buildButton.innerHTML = buildButton.disabled
    ? '<span class="play-icon">◌</span> Derleniyor…'
    : '<span class="play-icon">▶</span> Derle ve önizle';
  buildStatus.textContent = state.status === "building"
    ? "Derleniyor"
    : state.status === "preview_starting"
      ? "Emülatör açılıyor"
      : state.status === "failed"
        ? "Derleme hatası"
        : state.status === "succeeded"
          ? "Tamamlandı"
          : "Hazır";
  downloadButton.disabled = !state.apkReady;
  document.querySelector("#footer-state").textContent =
    state.status === "failed" ? "Derleme hatalarını günlükten incele" : "Kaynak dosyası yerel projeye kaydedilir";
}

async function startBuild() {
  if (buildButton.disabled) return;
  try {
    const result = await requestJson("/api/build", {
      method: "POST",
      body: JSON.stringify({ source: editor.value }),
    });
    lastJobId = result.id;
    showJob({
      status: "building",
      previewStatus: "waiting",
      apkReady: false,
      logs: ["Gradle derlemesi başlatıldı…"],
    });
    clearInterval(pollTimer);
    pollTimer = setInterval(pollBuild, 1000);
    await pollBuild();
  } catch (error) {
    buildStatus.textContent = "Başlatılamadı";
    appendLog([error.message]);
  }
}

async function pollBuild() {
  try {
    const state = await requestJson("/api/state");
    if (lastJobId && state.job.id && state.job.id !== lastJobId) return;
    showJob(state.job);
    if (state.job.status === "succeeded" || state.job.status === "failed") {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  } catch (error) {
    clearInterval(pollTimer);
    pollTimer = null;
    appendLog([`Yerel derleme sunucusuna bağlanılamadı: ${error.message}`]);
  }
}

async function refreshScreenshot() {
  try {
    const response = await fetch(`/api/screenshot?time=${Date.now()}`, { cache: "no-store" });
    if (!response.ok) return;
    const blob = await response.blob();
    const nextUrl = URL.createObjectURL(blob);
    previewImage.src = nextUrl;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = nextUrl;
  } catch {
    document.querySelector("#device-state").textContent = "Ekran görüntüsü alınamadı";
  }
}

function startScreenshotRefresh() {
  if (screenshotTimer) return;
  refreshScreenshot();
  screenshotTimer = setInterval(refreshScreenshot, 1500);
}

function stopScreenshotRefresh() {
  clearInterval(screenshotTimer);
  screenshotTimer = null;
}

editor.addEventListener("input", updateEditorMeta);
editor.addEventListener("input", scheduleCompletion);
editor.addEventListener("click", updateCursor);
editor.addEventListener("keyup", updateCursor);
editor.addEventListener("scroll", syncScroll);
editor.addEventListener("keydown", event => {
  if (event.key === "Tab") {
    if (completionSuggestion) {
      event.preventDefault();
      acceptCompletion();
      return;
    }
    event.preventDefault();
    const start = editor.selectionStart;
    const end = editor.selectionEnd;
    editor.setRangeText("    ", start, end, "end");
    updateEditorMeta();
  }
  if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
    event.preventDefault();
    startBuild();
  }
  if (event.ctrlKey && event.shiftKey && event.code === "Space") {
    event.preventDefault();
    triggerCompletion();
  }
});

buildButton.addEventListener("click", startBuild);
document.querySelector("#open-code").addEventListener("click", () => filePicker.click());
filePicker.addEventListener("change", async () => {
  const file = filePicker.files?.[0];
  if (!file) return;
  editor.value = await file.text();
  updateEditorMeta();
  filePicker.value = "";
});
aiToggle.addEventListener("click", async () => {
  const isOpen = !aiPanel.hidden;
  aiPanel.hidden = isOpen;
  workspace.classList.toggle("ai-open", !isOpen);
  aiToggle.setAttribute("aria-expanded", String(!isOpen));
  if (!isOpen) await loadAiModels();
});
aiModel.addEventListener("change", () => {
  localStorage.setItem("panpa-studio-ai-model", aiModel.value);
});
document.querySelector("#ai-form").addEventListener("submit", event => {
  event.preventDefault();
  const prompt = aiInput.value;
  aiInput.value = "";
  sendAiPrompt(prompt);
});
document.querySelectorAll("[data-ai-prompt]").forEach(button => {
  button.addEventListener("click", () => sendAiPrompt(button.dataset.aiPrompt));
});
completionTrigger.addEventListener("click", triggerCompletion);
document.querySelector("#completion-accept").addEventListener("click", acceptCompletion);
document.querySelector("#completion-dismiss").addEventListener("click", hideCompletion);
document.querySelector("#save-code").addEventListener("click", () => {
  const file = new Blob([editor.value], { type: "text/plain;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "MainActivity.kt";
  link.click();
  URL.revokeObjectURL(link.href);
});
document.querySelector("#clear-log").addEventListener("click", () => appendLog([]));
downloadButton.addEventListener("click", () => {
  window.location.href = "/download.apk";
});
document.querySelector("#refresh-preview").addEventListener("click", refreshScreenshot);
document.querySelector("#stop-emulator").addEventListener("click", async () => {
  try {
    await requestJson("/api/preview/stop", { method: "POST", body: "{}" });
    stopScreenshotRefresh();
    previewStatus.classList.remove("running");
    previewStatus.lastChild.textContent = " Sanal telefon kapatıldı";
    previewImage.hidden = true;
    previewPlaceholder.hidden = false;
    document.querySelector("#device-state").textContent = "Önizleme için tekrar derle";
  } catch (error) {
    appendLog([error.message]);
  }
});

previewImage.addEventListener("click", async event => {
  const rect = previewImage.getBoundingClientRect();
  try {
    await requestJson("/api/preview/tap", {
      method: "POST",
      body: JSON.stringify({
        x: (event.clientX - rect.left) / rect.width,
        y: (event.clientY - rect.top) / rect.height,
      }),
    });
    setTimeout(refreshScreenshot, 250);
  } catch (error) {
    appendLog([`Dokunma gönderilemedi: ${error.message}`]);
  }
});

async function initialize() {
  try {
    const state = await requestJson("/api/state");
    const saved = localStorage.getItem("panpa-studio-source");
    editor.value = saved || state.source || starterCode;
    updateEditorMeta();
    showJob(state.job);
    if (state.job.status === "building" || state.job.status === "preview_starting") {
      lastJobId = state.job.id;
      pollTimer = setInterval(pollBuild, 1000);
    }
  } catch (error) {
    editor.value = localStorage.getItem("panpa-studio-source") || starterCode;
    updateEditorMeta();
    appendLog([`Başlangıç verisi okunamadı: ${error.message}`]);
  }
}

initialize();
loadAiModels();
