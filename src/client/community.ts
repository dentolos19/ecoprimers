import { toast } from "./toast";
import { errorMessage } from "./utils";

const failure = "We could not update this post. Please try again.";

function show(form: HTMLFormElement, button: HTMLButtonElement, active: boolean, count: number) {
  button.ariaPressed = String(active);
  const icon = button.querySelector("i");
  if (icon) icon.className = `bi bi-${form.dataset.reaction}${active ? "-fill" : ""}`;
  const counter = button.querySelector("[data-count]");
  if (counter) counter.textContent = String(count);
}

/** Likes and saves update in place. Without this script, the forms reload the page at the same post. */
document.querySelectorAll<HTMLFormElement>("form[data-reaction]").forEach((form) => {
  const button = form.querySelector("button");
  if (!button) return;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (button.ariaBusy === "true") return;
    button.ariaBusy = "true";
    const active = button.ariaPressed === "true";
    const count = Number(button.querySelector("[data-count]")?.textContent) || 0;
    // Shows the result at once, and takes it back if the request fails.
    show(form, button, !active, count + (active ? -1 : 1));
    try {
      const response = await fetch(form.action, { method: "POST", headers: { Accept: "application/json" } });
      if (!response.ok || !response.headers.get("Content-Type")?.includes("json"))
        throw new Error(await errorMessage(response, failure));
      const data: { active: boolean; count: number } = await response.json();
      show(form, button, data.active, data.count);
    } catch (error) {
      show(form, button, active, count);
      toast(error instanceof TypeError || !(error instanceof Error) ? failure : error.message, "danger");
    } finally {
      button.ariaBusy = "false";
    }
  });
});
