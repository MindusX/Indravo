const form = document.getElementById("form");
const box = document.getElementById("messages");
const input = form.elements.message;
const $ = (id) => document.getElementById(id);
const label = form.dataset;
let controller = null;
let files = [];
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

function userMessage(node, text) {
  node.replaceChildren(el("div", text, "bubble"));
  const actions = el("div", "", "actions");
  actions.append(copyButton(() => text), button(label.reuse, () => { input.value = text.slice(0, 8000); grow(); input.focus(); }));
  node.append(actions);
}

const nearBottom = () => box.scrollHeight - box.scrollTop - box.clientHeight < 120;
const down = () => (box.scrollTop = box.scrollHeight);

function add(role, text) {
  $("empty")?.remove();
  const node = el("div", "", "msg " + role);
  if (role === "assistant") render(node, text);
  else userMessage(node, text);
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
  $("send").disabled = !input.value.trim() && !files.length;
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
      if (!data.get("regenerate")) memory.push({ role: "user", content: data.get("message") });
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

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (controller || (!input.value.trim() && !files.length)) return;
  const data = new FormData(form);
  const message = input.value + files.map((f) => `\n\n${f.name}\n\`\`\`\n${f.text}\n\`\`\``).join("");
  if (message.length > 30000) return alert(label.toolarge);
  data.set("message", message);
  if (prefs.get("haptic", "1") === "1") navigator.vibrate?.(10);
  add("user", message);
  input.value = "";
  files = [];
  showChips();
  grow();
  ask(data, add("assistant", ""));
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
  $("chips").replaceChildren(...files.map((file, index) => {
    const chip = button(file.name + " ×", () => { files.splice(index, 1); showChips(); });
    return chip;
  }));
  grow();
}

async function addFiles(list) {
  for (const file of list) {
    const text = file.size <= 80000 ? await file.text() : null;
    const total = files.reduce((n, f) => n + f.text.length, 0);
    if (text === null || text.includes("\u0000") || total + text.length > 20000) { alert(label.toolarge); continue; }
    files.push({ name: file.name, text });
  }
  showChips();
}

$("files").onchange = async (event) => {
  await addFiles(event.target.files);
  event.target.value = "";
};
for (const type of ["dragover", "dragleave", "drop"]) {
  document.addEventListener(type, (event) => {
    if (!event.dataTransfer?.types.includes("Files")) return;
    event.preventDefault();
    form.classList.toggle("dragging", type === "dragover");
    if (type === "drop") addFiles(event.dataTransfer.files);
  });
}

// Dictée : fonction du navigateur, absente de certains.
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Speech) {
  $("voice").hidden = false;
  $("voice").onclick = () => {
    const speech = new Speech();
    speech.lang = prefs.get("dictLang") || { fr: "fr-FR", en: "en-US", es: "es-DO" }[label.langCode];
    speech.onresult = (event) => { input.value = (input.value + " " + event.results[0][0].transcript).trim(); grow(); };
    speech.start();
  };
}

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
for (const node of box.querySelectorAll(".msg.user")) userMessage(node, node.textContent);
down();
