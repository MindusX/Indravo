// Préférences propres à l'appareil
const prefs = {
  get(key, fallback = "") {
    try { return localStorage.getItem("indravo." + key) ?? fallback; } catch { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem("indravo." + key, value); } catch { /* stockage bloqué */ }
  },
};
const root = document.documentElement;
const applyFonts = () => { root.dataset.font = prefs.get("font"); root.dataset.replyFont = prefs.get("replyFont"); };
applyFonts();

if (location.search === "?source=pwa") {
  const tab = prefs.get("defaultTab", "/");
  if (["/projets/", "/code/", "/artefacts/"].includes(tab)) location.replace(tab);
}
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

function toast(text) {
  const node = document.getElementById("toast");
  node.textContent = text;
  node.hidden = false;
  setTimeout(() => (node.hidden = true), 8000);
}

for (const field of document.querySelectorAll("[data-pref]")) {
  const key = field.dataset.pref;
  if (field.type === "checkbox") field.checked = prefs.get(key, field.dataset.default) === "1";
  else field.value = prefs.get(key, field.value);
  field.addEventListener("change", async () => {
    if (key === "notify" && field.checked) {
      field.checked = "Notification" in window && (await Notification.requestPermission()) === "granted";
    }
    prefs.set(key, field.type === "checkbox" ? (field.checked ? "1" : "0") : field.value);
    applyFonts();
  });
}

document.addEventListener("submit", (event) => {
  const question = event.target.dataset.confirm;
  if (question && !confirm(question)) event.preventDefault();
});
document.addEventListener("click", async (event) => {
  const target = event.target.closest("button, .shade");
  if (!target) return;
  if (target.hasAttribute("data-menu")) document.body.classList.toggle("menu");
  if (target.dataset.lang) {
    document.cookie = "lang=" + target.dataset.lang + "; path=/; max-age=31536000; samesite=lax";
    location.reload();
  }
  if (target.hasAttribute("data-copy")) await navigator.clipboard.writeText(target.previousElementSibling.textContent);
});

// Photo de profil : réduite à 128 px avant l'envoi
document.getElementById("photo")?.addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const image = await createImageBitmap(file);
  const side = Math.min(image.width, image.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  canvas.getContext("2d").drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, 128, 128);
  const data = canvas.toDataURL("image/jpeg", 0.85);
  document.getElementById("avatar").value = data;
  const current = document.querySelector(".center .avatar");
  const preview = document.createElement("img");
  preview.className = "avatar";
  preview.src = data;
  current.replaceWith(preview);
});

document.getElementById("connector-search")?.addEventListener("input", (event) => {
  const query = event.target.value.toLowerCase();
  for (const row of document.querySelectorAll(".connector")) row.hidden = !row.textContent.toLowerCase().includes(query);
});

// Installation de l'application
let installPrompt = null;
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  const button = document.getElementById("install");
  if (button) button.hidden = false;
});
document.getElementById("install")?.addEventListener("click", async () => {
  await installPrompt?.prompt();
  installPrompt = null;
  document.getElementById("install").hidden = true;
});

const greeting = document.getElementById("greeting");
if (greeting) {
  const hour = new Date().getHours();
  const word = hour >= 5 && hour < 12 ? greeting.dataset.morning : hour >= 12 && hour < 18 ? greeting.dataset.afternoon : greeting.dataset.evening;
  greeting.textContent = word + ", " + greeting.dataset.name;
}

const pause = Number(prefs.get("breakMinutes", "0"));
if (pause > 0) {
  let start = 0;
  try {
    start = Number(sessionStorage.getItem("indravo.start")) || Date.now();
    sessionStorage.setItem("indravo.start", start);
  } catch { start = Date.now(); }
  setTimeout(() => toast(document.body.dataset.break), Math.max(0, start + pause * 60000 - Date.now()));
}
