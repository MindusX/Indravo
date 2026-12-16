const form = document.getElementById("form");
const box = document.getElementById("messages");
const input = form.elements.message;
const $ = (id) => document.getElementById(id);
const label = form.dataset;
let controller = null;
let files = [];
let pending = 0; // fichiers en cours de lecture
let recorder = null;
const privateChat = form.elements.incognito.value === "1";
const memory = []; // discussion privée : conservée seulement dans cette page

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

// Markdown simplifié. Tout passe par textContent : aucun HTML du modèle n'est exécuté ici.
function inline(node, text) {
  for (const part of text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/)) {
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) node.append(el("code", part.slice(1, -1)));
    else if (part.startsWith("**") && part.endsWith("**") && part.length > 4) node.append(el("strong", part.slice(2, -2)));
    else node.append(part);
  }
}

const KEYWORDS = "const|let|var|function|return|if|else|for|while|class|import|from|export|def|async|await|try|catch|except|new|select|where|True|False|None|true|false|null";
const TOKENS = new RegExp(`(\\/\\/[^\\n]*|#\\s[^\\n]*)|("(?:\\\\.|[^"\\\\\\n])*"|'(?:\\\\.|[^'\\\\\\n])*')|\\b(${KEYWORDS})\\b|\\b(\\d+(?:\\.\\d+)?)\\b`, "g");

function highlight(code) {
  const pre = el("pre");
  let last = 0;
  for (const match of code.matchAll(TOKENS)) {
    const cls = match[1] ? "c" : match[2] ? "s" : match[3] ? "k" : "n";
    pre.append(code.slice(last, match.index), el("span", match[0], cls));
    last = match.index + match[0].length;
  }
  pre.append(code.slice(last));
  return pre;
}

function button(text, action) {
  const node = el("button", text, "ghost small");
  node.type = "button";
  node.onclick = action;
  return node;
}

function copyButton(getText) {
  const node = button(label.copyLabel, async () => {
    await navigator.clipboard.writeText(getText());
    node.textContent = label.copied;
    setTimeout(() => (node.textContent = label.copyLabel), 1500);
  });
  return node;
}

function save(blob, name) {
  const link = el("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

// PDF et ZIP sont fabriqués par le serveur à partir du texte affiché.
function fileButton(text, payload) {
  const node = button(text, async () => {
    node.disabled = true;
    const data = new FormData();
    data.set("csrfmiddlewaretoken", form.elements.csrfmiddlewaretoken.value);
    data.set("data", JSON.stringify(payload));
    try {
      const response = await fetch("/fichiers/", { method: "POST", body: data });
      if (!response.ok || response.redirected) throw new Error();
      save(await response.blob(), payload.name.split("/").pop().replace(/\.\w+$/, "") + "." + payload.kind);
    } catch { alert(label.error); }
    node.disabled = false;
  });
  return node;
}

function codeBlock(lang, code) {
  const wrap = el("div", "", "code");
  const bar = el("div", "", "row");
  bar.append(el("span", lang || "code"), el("span", "", "grow"), copyButton(() => code));
  if (/(^|\.)(html|svg)$/.test(lang) && prefs.get("htmlPreview", "1") === "1") {
    bar.append(button(label.preview, () => {
      $("panel").querySelector("iframe").srcdoc = code; // iframe isolé (sandbox)
      $("panel").hidden = false;
    }));
  }
  wrap.append(bar, highlight(code));
  return wrap;
}

function table(lines) {
  const node = el("table");
  lines.filter((line) => !/^[\s|:-]+$/.test(line)).forEach((line, index) => {
    const row = node.insertRow();
    for (const cell of line.trim().replace(/^\||\|$/g, "").split("|")) {
      const item = el(index ? "td" : "th");
      inline(item, cell.trim());
      row.append(item);
    }
  });
  const scroll = el("div", "", "scroll");
  scroll.append(node);
  return scroll;
}

function render(node, text) {
  node.replaceChildren();
  node.dataset.raw = text;
  const body = el("div");
  const parts = text.split(/(`{3,4})([\w+-]*)([^\n]*)\n([\s\S]*?)(?:\1|$)/);
  const found = [];
  for (let i = 0; i < parts.length; i += 5) {
    const lines = parts[i].split("\n");
    for (let j = 0; j < lines.length; j++) {
      if (lines[j].startsWith("|")) {
        const rows = [];
        while (lines[j]?.startsWith("|")) rows.push(lines[j++]);
        j--;
        body.append(table(rows));
        continue;
      }
      const heading = lines[j].match(/^#{1,4} (.*)/);
      const bullet = lines[j].match(/^\s*[-*] (.*)/);
      const row = el("div", "", heading ? "h" : bullet ? "li" : "line");
      inline(row, heading ? heading[1] : bullet ? bullet[1] : lines[j]);
      body.append(row);
    }
    if (i + 4 < parts.length) {
      const lang = parts[i + 2].toLowerCase();
      const code = parts[i + 4];
      const name = parts[i + 3].match(/filename=["']?([^"'\n]+?)["']?\s*$/)?.[1];
      body.append(codeBlock(name || lang, code));
      if (name) found.push({ name, content: code });
      else if (lang === "pdf") found.push({ name: "document.pdf", content: code });
    }
  }
  const actions = el("div", "", "actions");
  actions.append(copyButton(() => text));
  if ("speechSynthesis" in window) {
    actions.append(button(label.listen, () => {
      if (speechSynthesis.speaking) return speechSynthesis.cancel();
      const speech = new SpeechSynthesisUtterance(text.replace(/```[\s\S]*?```/g, "").replace(/[*#`|]/g, ""));
      speech.lang = label.langCode;
      speech.rate = Number(prefs.get("rate", "1"));
      speechSynthesis.speak(speech);
    }));
  }
  actions.append(fileButton("PDF", { kind: "pdf", name: "indravo", content: text }));
  const downloads = el("div", "", "downloads");
  for (const file of found) {
    downloads.append(file.name.toLowerCase().endsWith(".pdf")
      ? fileButton(`${label.pdf} : ${file.name}`, { kind: "pdf", name: file.name, content: file.content })
      : button(`${label.file} ${file.name}`, () => save(new Blob([file.content]), file.name.split("/").pop())));
  }
  if (found.length) downloads.append(fileButton(label.zip, { kind: "zip", name: "indravo", files: found }));
  node.append(body, downloads, actions);
}

const BLOCK = /\n*\[\[(fichier|image): ([^\]\n]*)\]\](?:\n(`{5,})\n[\s\S]*?\n\3)?/g;

// Les fichiers joints sont montrés par leur nom, pas par leur contenu.
function userMessage(node, text, images = [], audio = "") {
  const names = [...text.matchAll(BLOCK)].map((m) => [m[1], m[2]]);
  const shown = text.replace(BLOCK, "").trim();
  node.replaceChildren();
  for (const src of images) {
    const picture = el("img", "", "thumb");
    picture.src = src;
    node.append(picture);
  }
  for (const [kind, name] of names) {
    if (kind === "fichier" || !images.length) node.append(el("span", "📎 " + name, "attachment"));
  }
  if (audio) {
    const player = el("audio");
    player.controls = true;
    player.src = audio;
    node.append(player);
  }
  if (shown) node.append(el("div", shown, "bubble"));
  const actions = el("div", "", "actions");
  actions.append(copyButton(() => text), button(label.reuse, () => { input.value = shown.slice(0, 8000); grow(); input.focus(); }));
  node.append(actions);
}

const nearBottom = () => box.scrollHeight - box.scrollTop - box.clientHeight < 120;
const down = () => (box.scrollTop = box.scrollHeight);

function add(role, text, images, audio) {
  $("empty")?.remove();
  const node = el("div", "", "msg " + role);
  if (role === "assistant") render(node, text);
  else userMessage(node, text, images, audio);
  box.append(node);
  down();
  return node;
}

function busy(state) {
  $("send").hidden = state;
  $("stop").hidden = !state;
  $("regen").hidden = state || (privateChat ? !memory.length : !form.elements.conversation.value);
}

function grow() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 200) + "px";
  $("send").disabled = !recorder && (pending > 0 || (!input.value.trim() && !files.length));
}

async function nameChat({ id, link }) {
  const data = new FormData();
  data.set("csrfmiddlewaretoken", form.elements.csrfmiddlewaretoken.value);
  const response = await fetch(`/c/${id}/titre/`, { method: "POST", body: data }).catch(() => null);
  const result = await response?.json().catch(() => null);
  if (result?.title) link.textContent = result.title;
}

async function ask(data, reply) {
  controller = new AbortController();
  if (privateChat) data.set("history", JSON.stringify(memory.slice(-20)));
  busy(true);
  let text = "";
  let fresh = null; // discussion à nommer
  reply.replaceChildren(el("div", "", "typing"));
  try {
    const response = await fetch(form.action, { method: "POST", body: data, signal: controller.signal });
    const id = response.headers.get("X-Conversation-Id");
    if (!id) {
      const error = await response.json().catch(() => ({}));
      reply.textContent = error.error || label.error;
      return;
    }
    if (id !== "incognito" && !form.elements.conversation.value) {
      const link = el("a", label.newChat, "active");
      fresh = { id, link };
      link.href = "/c/" + id + "/";
      link.classList.add("recent");
      $("recent").prepend(link);
    }
    if (id !== "incognito") {
      form.elements.conversation.value = id;
      history.replaceState(null, "", "/c/" + id + "/");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      text += decoder.decode(value, { stream: true });
      const stick = nearBottom();
      render(reply, text);
      if (stick) down();
    }
  } catch (error) {
    if (error.name !== "AbortError") reply.textContent = label.error;
    else if (!text) reply.textContent = "";
  } finally {
    if (privateChat && text) {
      if (!data.get("regenerate")) memory.push({ role: "user", content: data.get("message"), images: JSON.parse(data.get("images") || "[]") });
      memory.push({ role: "assistant", content: text });
    }
    if (document.hidden && text && prefs.get("notify") === "1") {
      navigator.serviceWorker?.ready.then((sw) => sw.showNotification("Indravo", { body: text.slice(0, 120), icon: "/static/icon-192.png" }));
    }
    controller = null;
    busy(false);
    if (fresh) nameChat(fresh);
  }
}

function send(extra = "", audio = "") {
  const typed = [input.value.trim(), extra].filter(Boolean).join("\n");
  const images = files.flatMap((f) => f.images || []).slice(0, 4);
  const blocks = files.map((f) => f.text
    ? `[[${f.images ? "image" : "fichier"}: ${f.name}]]\n\`\`\`\`\`\n${f.text}\n\`\`\`\`\``
    : `[[${f.images ? "image" : "fichier"}: ${f.name}]]`);
  const message = [typed, ...blocks].filter(Boolean).join("\n\n");
  if (!message) return;
  if (message.length > Number(label.max) + 12000) return alert(label.long);
  const data = new FormData(form);
  data.set("message", message);
  data.set("images", JSON.stringify(images));
  if (prefs.get("haptic", "1") === "1") navigator.vibrate?.(10);
  add("user", message, images, audio);
  input.value = "";
  files = [];
  showChips();
  grow();
  ask(data, add("assistant", ""));
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (recorder) return recorder.stop(); // « envoyer » termine et envoie le message vocal
  if (!controller && !pending) send();
});

$("stop").onclick = () => controller?.abort();

$("regen").onclick = () => {
  if (controller) return;
  const data = new FormData(form);
  data.set("regenerate", "1");
  if (privateChat && memory.at(-1)?.role === "assistant") memory.pop();
  const last = box.lastElementChild;
  const reply = last?.classList.contains("assistant") ? last : add("assistant", "");
  ask(data, reply);
};

function showChips() {
  const chips = files.map((file, index) => button(file.name + " ×", () => { files.splice(index, 1); showChips(); }));
  if (pending) chips.push(el("span", label.reading, "dim small"));
  $("chips").replaceChildren(...chips);
  grow();
}

async function upload(file, name = file.name) {
  const data = new FormData();
  data.set("csrfmiddlewaretoken", form.elements.csrfmiddlewaretoken.value);
  data.set("file", file, name);
  data.set("language", (prefs.get("dictLang") || "").slice(0, 2));
  const response = await fetch("/lire/", { method: "POST", body: data });
  const result = await response.json().catch(() => ({}));
  if (!response.ok || typeof result.text !== "string") throw new Error(result.error || label.error);
  return result.text;
}

// Réduit une image (ou une image de vidéo) avant l'envoi.
function toJpeg(source, width, height) {
  const scale = Math.min(1, 1024 / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.8);
}

async function imageData(file) {
  const bitmap = await createImageBitmap(file);
  return toJpeg(bitmap, bitmap.width, bitmap.height);
}

const once = (target, name) => new Promise((resolve, reject) => {
  const timer = setTimeout(reject, 8000);
  target.addEventListener(name, () => { clearTimeout(timer); resolve(); }, { once: true });
});

async function videoFrames(file) {
  const video = el("video");
  video.muted = true;
  video.playsInline = true;
  video.preload = "auto";
  video.src = URL.createObjectURL(file);
  const frames = [];
  try {
    await once(video, "loadeddata");
    for (const part of [0.25, 0.75]) {
      if (Number.isFinite(video.duration)) {
        const seeked = once(video, "seeked");
        video.currentTime = video.duration * part;
        await seeked;
      }
      frames.push(toJpeg(video, video.videoWidth, video.videoHeight));
    }
  } finally {
    URL.revokeObjectURL(video.src);
  }
  return frames;
}

async function readFile(file) {
  if (file.type.startsWith("image/")) return { name: file.name, images: [await imageData(file)], text: "" };
  if (file.size > 25 * 1024 * 1024) throw new Error(label.toolarge);
  if (file.type.startsWith("video/")) {
    const [frames, speech] = await Promise.allSettled([videoFrames(file), upload(file)]);
    const images = frames.status === "fulfilled" ? frames.value : [];
    const text = speech.status === "fulfilled" ? speech.value : "";
    if (!images.length && !text) throw speech.reason;
    return { name: file.name, images: images.length ? images : undefined, text };
  }
  return { name: file.name, text: await upload(file) };
}

async function addFiles(list) {
  for (const file of [...list].slice(0, 5)) {
    pending++;
    showChips();
    try {
      const item = await readFile(file);
      const room = Number(label.max) - files.reduce((n, f) => n + f.text.length, 0);
      if (item.text.length > room) item.text = item.text.slice(0, Math.max(0, room)) + "\n" + label.truncated;
      files.push(item);
    } catch (error) {
      alert(`${file.name} : ${error?.message || label.toolarge}`);
    }
    pending--;
    showChips();
  }
}

$("files").onchange = async (change) => {
  const list = [...change.target.files];
  change.target.value = "";
  await addFiles(list);
};
for (const type of ["dragover", "dragleave", "drop"]) {
  document.addEventListener(type, (drag) => {
    if (!drag.dataTransfer?.types.includes("Files")) return;
    drag.preventDefault();
    form.classList.toggle("dragging", type === "dragover");
    if (type === "drop") addFiles(drag.dataTransfer.files);
  });
}
input.addEventListener("paste", (paste) => {
  if (paste.clipboardData?.files.length) { paste.preventDefault(); addFiles(paste.clipboardData.files); }
});

// Message vocal : toucher le micro pour enregistrer, puis le micro ou « envoyer » pour l'envoyer.
async function record() {
  if (recorder) return recorder.stop();
  if (controller || pending) return;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recorder = new MediaRecorder(stream);
  } catch {
    stream?.getTracks().forEach((track) => track.stop());
    return alert(label.micDenied);
  }
  const chunks = [];
  const active = recorder;
  const started = Date.now();
  let cancelled = false;
  const timer = setInterval(() => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    $("rec-time").textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    if (seconds >= 300) active.stop();
  }, 500);
  $("rec-cancel").onclick = () => { cancelled = true; active.stop(); };
  active.ondataavailable = (chunk) => chunks.push(chunk.data);
  active.onstop = async () => {
    clearInterval(timer);
    stream.getTracks().forEach((track) => track.stop());
    recorder = null;
    $("recorder").hidden = true;
    $("voice").classList.remove("solid");
    $("rec-time").textContent = "0:00";
    if (cancelled) return grow();
    const type = active.mimeType || "audio/webm";
    const blob = new Blob(chunks, { type });
    pending++;
    showChips();
    let spoken = "";
    try {
      spoken = await upload(blob, type.includes("mp4") ? "vocal.m4a" : type.includes("ogg") ? "vocal.ogg" : "vocal.webm");
    } catch (error) {
      alert(error.message);
    }
    pending--;
    showChips();
    if (spoken) send("🎤 " + spoken, URL.createObjectURL(blob));
  };
  active.start();
  $("recorder").hidden = false;
  $("voice").classList.add("solid");
  grow();
}
$("voice").onclick = record;
if (!navigator.mediaDevices || !window.MediaRecorder) $("voice").hidden = true;

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});

input.addEventListener("input", grow);
box.addEventListener("scroll", () => ($("bottom").hidden = nearBottom()));
$("bottom").onclick = down;
$("close").onclick = () => ($("panel").hidden = true);
for (const node of box.querySelectorAll(".msg.assistant")) render(node, node.textContent);
for (const node of box.querySelectorAll(".msg.user")) userMessage(node, node.textContent, [...node.querySelectorAll("img")].map((i) => i.src));
down();
