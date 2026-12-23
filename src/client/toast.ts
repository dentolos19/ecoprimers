const toasterElement = document.getElementById("toaster");
const icons: Record<string, string> = { danger: "exclamation-circle-fill", success: "check-circle-fill" };

/** Closes a toast after a while, unless it reports a problem or someone is reading or using it. */
export function closeLater(element: HTMLElement) {
  if (element.classList.contains("toast-danger")) return;
  let timer: number | undefined;
  const start = () => {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => element.remove(), 6000);
  };
  const stop = () => window.clearTimeout(timer);
  element.addEventListener("pointerenter", stop);
  element.addEventListener("pointerleave", start);
  element.addEventListener("focusin", stop);
  element.addEventListener("focusout", start);
  start();
}

/** Shows a message with the same markup as `components/toast.html`. */
export function toast(message: string, category: string) {
  if (!toasterElement) return;

  // Bootstrap only hides closed toasts. A repeated message replaces the one already shown.
  toasterElement.querySelectorAll<HTMLElement>(".toast").forEach((element) => {
    if (!element.classList.contains("show") || element.textContent?.trim() === message) element.remove();
  });

  const element = document.createElement("div");
  element.className = `toast toast-${category} show`;
  element.role = category === "danger" ? "alert" : "status";
  const row = document.createElement("div");
  row.className = "d-flex align-items-start";
  const body = document.createElement("div");
  body.className = "toast-body";
  const icon = document.createElement("i");
  icon.className = `bi bi-${icons[category] ?? "info-circle-fill"}`;
  icon.ariaHidden = "true";
  const text = document.createElement("span");
  text.textContent = message;
  body.append(icon, text);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn-close";
  button.dataset.bsDismiss = "toast";
  button.ariaLabel = "Close";

  row.append(body, button);
  element.appendChild(row);
  toasterElement.appendChild(element);
  closeLater(element);
}
