import { closeLater, toast } from "./toast";

export { toast };

/** Asks in the shared dialog before a form with `data-confirm` is submitted, and resolves to the answer. */
function confirmSubmit(form: HTMLFormElement): Promise<boolean> {
  const dialog = document.querySelector<HTMLElement>("#confirm");
  const title = document.querySelector<HTMLElement>("#confirm-title");
  const message = document.querySelector<HTMLElement>("#confirm-message");
  const action = document.querySelector<HTMLButtonElement>("#confirm-action");
  if (!dialog || !title || !message || !action) return Promise.resolve(false);

  title.textContent = form.dataset.confirmTitle ?? "Are You Sure?";
  message.textContent = form.dataset.confirm ?? "";
  action.textContent = form.dataset.confirmAction ?? "Continue";

  const modal = bootstrap.Modal.getOrCreateInstance(dialog);
  return new Promise((resolve) => {
    let confirmed = false;
    const accept = () => {
      confirmed = true;
      modal.hide();
    };
    action.addEventListener("click", accept);
    dialog.addEventListener("shown.bs.modal", () => action.focus(), { once: true });
    dialog.addEventListener(
      "hidden.bs.modal",
      () => {
        action.removeEventListener("click", accept);
        resolve(confirmed);
      },
      { once: true },
    );
    modal.show();
  });
}

const confirmed = new WeakSet<HTMLFormElement>();
const spinner = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span>';

/** Disables a form's submit button and shows progress until the next page loads. */
function showProgress(button: HTMLButtonElement) {
  // The browser reads the button's name and value after this event, so it is disabled just after.
  window.setTimeout(() => {
    button.disabled = true;
    button.dataset.pending = button.innerHTML;
    if (button.dataset.pendingLabel) button.textContent = button.dataset.pendingLabel;
    button.insertAdjacentHTML("afterbegin", spinner);
  });
}

// Runs after a page's own submit handlers, so forms they handle with `fetch` are left alone.
window.addEventListener("submit", async (event) => {
  const form = event.target;
  if (event.defaultPrevented || !(form instanceof HTMLFormElement)) return;
  const submitter = event.submitter instanceof HTMLButtonElement ? event.submitter : null;

  if (form.dataset.confirm !== undefined && !confirmed.has(form)) {
    event.preventDefault();
    if (await confirmSubmit(form)) {
      confirmed.add(form);
      form.requestSubmit(submitter);
    }
    return;
  }

  confirmed.delete(form);
  if (submitter) showProgress(submitter);
});

// The browser's Back button can restore a page with its button still disabled.
window.addEventListener("pageshow", () => {
  document.querySelectorAll<HTMLButtonElement>("button[data-pending]").forEach((button) => {
    button.disabled = false;
    // The button's own markup, saved before the spinner was added.
    button.innerHTML = button.dataset.pending ?? "";
    delete button.dataset.pending;
  });
});

const imageTypes = ["image/gif", "image/jpeg", "image/png"];
const imageLimit = 8 * 1024 * 1024;

/** Shows the photo chosen in an upload area, or why it cannot be used. The server checks it again. */
function setUpUpload(area: HTMLElement) {
  const input = area.querySelector<HTMLInputElement>("input[type=file]");
  const preview = area.querySelector<HTMLImageElement>("img");
  const icon = area.querySelector<HTMLElement>("i");
  const name = area.querySelector<HTMLElement>(".upload-name");
  const problem = area.parentElement?.querySelector<HTMLElement>("[role=alert]");
  if (!input || !preview || !icon || !name || !problem) return;
  const original = { hidden: preview.hidden, name: name.textContent, source: preview.src };
  let url = "";

  input.addEventListener("change", () => {
    URL.revokeObjectURL(url);
    const file = input.files?.[0];
    const accepted = file && imageTypes.includes(file.type) && file.size <= imageLimit;
    problem.textContent = file && !accepted ? "Choose a PNG, JPEG, or GIF image under 8 MB." : "";
    if (!accepted) input.value = "";
    url = accepted ? URL.createObjectURL(file) : "";
    preview.src = url || original.source;
    preview.hidden = !url && original.hidden;
    icon.hidden = !preview.hidden;
    name.textContent = accepted ? file.name : original.name;
  });
  for (const type of ["dragenter", "dragover"]) area.addEventListener(type, () => area.classList.add("dragging"));
  for (const type of ["dragleave", "drop"]) area.addEventListener(type, () => area.classList.remove("dragging"));
}

/** Makes a button show or hide the password beside it. It stays hidden without this script. */
function setUpPassword(button: HTMLButtonElement) {
  const input = document.getElementById(button.dataset.showPassword ?? "");
  if (!(input instanceof HTMLInputElement)) return;
  button.hidden = false;
  button.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", show ? "Hide Password" : "Show Password");
  });
}

// On phones the admin links scroll sideways, so the current one may start out of view.
const adminLink = document.querySelector<HTMLElement>(".sidenav [aria-current]");
if (adminLink?.parentElement) {
  const { parentElement: links } = adminLink;
  links.scrollLeft = adminLink.offsetLeft - links.offsetLeft - (links.clientWidth - adminLink.offsetWidth) / 2;
}

document.querySelectorAll<HTMLElement>("[data-upload]").forEach(setUpUpload);
document.querySelectorAll<HTMLButtonElement>("[data-show-password]").forEach(setUpPassword);
document.querySelectorAll<HTMLElement>("#toaster .toast").forEach(closeLater);

document.querySelectorAll<HTMLImageElement>("img:not([data-upload] img)").forEach((img) => {
  const usePlaceholder = () => {
    img.onerror = null;
    img.src = "/static/img/placeholder.png";
  };
  if (img.complete && img.naturalWidth === 0 && img.getAttribute("src")) usePlaceholder();
  else img.onerror = usePlaceholder;
});
