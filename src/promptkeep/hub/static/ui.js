// Everything works without this file; it only makes the pages nicer to use.

// Times are sent in UTC; show them on this computer's clock.
const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" });
const dayAndYear = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" });
const clock = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });
for (const element of document.querySelectorAll("time[datetime]")) {
  const moment = new Date(element.dateTime);
  if (Number.isNaN(moment.getTime())) continue;
  const thisYear = moment.getFullYear() === new Date().getFullYear();
  element.textContent = `${(thisYear ? day : dayAndYear).format(moment)}, ${clock.format(moment)}`;
  element.title = moment.toString();
}

// Copies an install command; where the browser forbids that, selects it instead.
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const source = document.getElementById(button.dataset.copy);
  const label = button.querySelector("span");
  try {
    await navigator.clipboard.writeText(source.textContent);
    label.textContent = "Copied";
  } catch {
    getSelection().selectAllChildren(source);
    label.textContent = "Press ⌘C or Ctrl+C";
  }
});
