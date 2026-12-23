import DOMPurify from "dompurify";
import { marked } from "marked";

// Members and AI models write this Markdown, so it may only format text. Styles, controls, and `data-` attributes could
// imitate or drive the app's own interface, and remote images would tell their host who read a message.
const options = {
  ALLOW_DATA_ATTR: false,
  FORBID_ATTR: ["class", "id", "name", "style"],
  FORBID_TAGS: [
    "audio",
    "button",
    "dialog",
    "form",
    "img",
    "input",
    "math",
    "picture",
    "select",
    "style",
    "svg",
    "textarea",
    "video",
  ],
};

export function renderMarkdown(value: string): string {
  return DOMPurify.sanitize(marked.parse(value, { async: false }), options);
}
