export { toast } from "./toast";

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
const spinner = '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>';

/** Disables a form's submit button and shows progress until the next page loads. */
function showProgress(button: HTMLButtonElement) {
  // The browser reads the button's name and value after this event, so it is disabled just after.
  window.setTimeout(() => {
    button.disabled = true;
    button.dataset.pending = "";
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
    delete button.dataset.pending;
    button.querySelector(".spinner-border")?.remove();
  });
});

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-bs-toggle='tooltip']").forEach((element) => new bootstrap.Tooltip(element));

  document.querySelectorAll("img").forEach((img) => {
    const usePlaceholder = () => {
      img.onerror = null;
      img.src = "/static/img/placeholder.png";
    };
    if (img.complete && img.naturalWidth === 0) usePlaceholder();
    else img.onerror = usePlaceholder;
  });
});
