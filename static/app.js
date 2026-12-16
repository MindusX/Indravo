document.addEventListener("submit", (event) => {
  const question = event.target.dataset.confirm;
  if (question && !confirm(question)) event.preventDefault();
});

document.addEventListener("click", async (event) => {
  const target = event.target.closest("button, .shade");
  if (!target) return;
  if (target.hasAttribute("data-menu")) document.body.classList.toggle("menu");
  if (target.hasAttribute("data-theme-toggle")) {
    const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    document.cookie = "theme=" + theme + "; path=/; max-age=31536000; samesite=lax";
  }
  if (target.dataset.lang) {
    document.cookie = "lang=" + target.dataset.lang + "; path=/; max-age=31536000; samesite=lax";
    location.reload();
  }
  if (target.hasAttribute("data-copy")) await navigator.clipboard.writeText(target.previousElementSibling.textContent);
});

// Historique : regroupé par date et filtrable
const recent = document.getElementById("recent");
if (recent) {
  let previous = "";
  for (const link of recent.querySelectorAll("a[data-date]")) {
    const days = (new Date().setHours(0, 0, 0, 0) - new Date(link.dataset.date).setHours(0, 0, 0, 0)) / 864e5;
    const group = days < 1 ? recent.dataset.today : days < 7 ? recent.dataset.week : recent.dataset.older;
    if (group !== previous) {
      const title = document.createElement("h4");
      title.textContent = previous = group;
      link.before(title);
    }
  }
  document.getElementById("filter").addEventListener("input", (event) => {
    const query = event.target.value.toLowerCase();
    for (const link of recent.querySelectorAll("a")) link.hidden = !link.textContent.toLowerCase().includes(query);
    for (const title of recent.querySelectorAll("h4")) title.hidden = !!query;
  });
}
