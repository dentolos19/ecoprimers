type Turnstile = {
  render(element: HTMLElement, options: Record<string, unknown>): string | undefined;
  remove(widget: string): void;
};

const unavailable = "The security check could not load. Check your connection, then open this reward again.";

/** Waits for Cloudflare's script, which loads on its own time. */
async function loadTurnstile(): Promise<Turnstile | undefined> {
  for (let attempt = 0; attempt < 50; attempt++) {
    const { turnstile } = window as Window & { turnstile?: Turnstile };
    if (turnstile) return turnstile;
    await new Promise((resolve) => window.setTimeout(resolve, 200));
  }
  return undefined;
}

/** Runs the security check only while its dialog is open, since an answer expires after five minutes. */
document.querySelectorAll<HTMLElement>("[data-turnstile]").forEach((container) => {
  const dialog = container.closest<HTMLElement>(".modal");
  const status = dialog?.querySelector<HTMLElement>(".turnstile-status");
  const button = dialog?.querySelector<HTMLButtonElement>("button[type=submit]");
  if (!dialog || !status || !button) return;
  let widget: string | undefined;

  const update = (ready: boolean, text: string) => {
    button.disabled = !ready;
    status.textContent = text;
  };

  dialog.addEventListener("shown.bs.modal", async () => {
    update(false, "Checking that you are a person…");
    const turnstile = await loadTurnstile();
    // The dialog may have closed while the script loaded.
    if (!dialog.classList.contains("show") || widget) return;
    if (!turnstile) {
      update(false, unavailable);
      return;
    }
    widget = turnstile.render(container, {
      sitekey: container.dataset.sitekey,
      action: container.dataset.action,
      theme: container.dataset.theme,
      size: "flexible",
      callback: () => update(true, ""),
      "expired-callback": () => update(false, "The check expired and is running again."),
      "error-callback": () => update(false, unavailable),
    });
  });

  dialog.addEventListener("hidden.bs.modal", async () => {
    if (widget) (await loadTurnstile())?.remove(widget);
    widget = undefined;
  });
});
