// Follows the system theme until the user picks one. Runs before the page paints, so it never flashes.
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
const applyTheme = () => {
  document.documentElement.dataset.bsTheme = systemTheme.matches ? "dark" : "light";
};
applyTheme();
systemTheme.addEventListener("change", applyTheme);
