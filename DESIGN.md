# Design System

Eco Primers looks like a garden club, not a dashboard: forest and leaf greens, friendly round letters, and corners shaped like a leaf.

## Framework

- Pages are server-rendered Jinja templates in [`src/templates/`](src/templates/), all extending [`base.html`](src/templates/base.html).
- Bootstrap 5.3 provides the components and utilities, loaded from a CDN with Bootstrap Icons. Do not add a second icon set.
- Client behavior lives in TypeScript under [`src/client/`](src/client/), bundled by Bun into `public/static/js/`. Chart.js renders charts, and Marked with DOMPurify renders Markdown in chat, messages, and dashboard recommendations.
- Forms and links work without the scripts, except the captcha, messages, and Eco Bot. A script only makes them quicker, such as a like that updates in place.

## Styling

Custom styles live in [`public/static/css/`](public/static/css/).

- `theme.css` holds the tokens and applies them to Bootstrap. Change a color, font, or radius there, never in a page.
- `base.css` holds the app shell and the shared components.
- `home.css` and `conversation.css` hold what only the home page, or messages and Eco Bot, use.

### Colors

| Token          | Light     | Dark      | Use                                                   |
| -------------- | --------- | --------- | ----------------------------------------------------- |
| `--page`       | `#f4f7f1` | `#0e1712` | Page background                                       |
| `--surface`    | `#ffffff` | `#15211a` | Cards, fields, and bars                               |
| `--forest`     | `#123d29` | `#17301f` | The hero and the points balance, always with white    |
| `--leaf-color` | `#1f7a45` | `#a4d65e` | Primary buttons, icons, and the current page          |
| `--lime`       | `#a4d65e` | `#a4d65e` | Points and buttons on `--forest`; never text on white |

Charts use `--chart-earned` and `--chart-redeemed`, a pair that stays apart for color-blind readers in both themes.

### Type

Gabarito sets headings, points, and dates. Atkinson Hyperlegible Next, made for low vision, sets everything else. Both are served from `public/static/fonts/` under the SIL Open Font License, kept beside them.

### Shape

The leaf, with two opposite corners rounded, marks living things: photos, members, points, and dates (`--leaf`, `--leaf-small`, `--leaf-large`). Buttons, fields, and cards keep plain rounded corners. There are no gradients, glows, or decorative shapes, and only toasts, menus, and dialogs have a shadow.

## Theming

- `<html>` always has `data-bs-theme` set to `light` or `dark`. It follows the system until the member picks a theme in the account menu, which the session remembers. [`theme.ts`](src/client/theme.ts) applies the system theme before the page paints.
- Give a token a dark value in `theme.css` instead of writing `[data-bs-theme="dark"]` rules in components.

## Layout

- The page itself scrolls, between a top bar and a dock that stay in place. Messages and Eco Bot use the `app-fixed` layout, where only the conversation scrolls.
- From 992px, the top bar links to every section. Below that, a tab bar in the dock holds Home, Tasks, Events, Community, and Messages, and the account menu holds the rest.
- The dock ends with a slim notice that the app is a concept, not for use in real situations. It shows on every page.
- Content is at most 80rem wide, in line with the top bar. Forms and feeds use `page-narrow`.
- Admin pages extend [`admin/base.html`](src/templates/admin/base.html), which adds a labeled sidebar. Below 992px it becomes one row, and on phones two rows of three, so every link stays in view.

## Components

Shared partials and macros live in [`src/templates/components/`](src/templates/components/).

- `ui.html`: `icon`, `avatar`, `points`, `photo`, `day`, `empty`, `balance`, and `event_row`. Always show points with `points` and a missing photo with `photo`.
- `forms.html`: `field`, `password`, `area`, `image`, and `actions`. `auth.html` holds the sign-in layout, and `admin.html` the admin lists.
- Lists are `rows` of `row-item`, and pictures with an action are a `tile-grid` of `tile`. The heading's `stretched-link` makes the whole row or tile clickable.
- Buttons are `btn-primary` for the main action, `btn-secondary` for the rest, `btn-quiet` for icons inside a row, and `btn-danger` only where something is deleted. `btn-danger-quiet` leads to a deletion.
- Flash messages render as toasts. They close after six seconds, except for problems. The sign-in pages show them above the form instead, by setting `messages_in_page`. Client code creates the same toasts with [`toast.ts`](src/client/toast.ts).
- A form with `data-confirm`, `data-confirm-title`, and `data-confirm-action` asks in the shared dialog before it is submitted. Use it for every destructive action; admin deletions ask for the item's name on their own page instead.
- Submitting a form disables its button and shows a spinner, both from [`base.ts`](src/client/base.ts). Set `data-pending-label` to also change its text.
- Every chart has a table with the same numbers.

## Conventions

- Each page sets the `title` block and has one `h1` and one primary action.
- Every field has a visible label. Icon-only buttons have an `aria-label`, and decorative images an empty `alt`.
- Controls are at least 44px tall, focus is always visible, and text meets WCAG AA contrast in both themes. Pages fit a 320px screen.
- Lists and feeds have an empty state, and data loaded by scripts has loading and error states with Try Again.
- A member's or administrator's list of transactions shows what the points were for as the heading and what happened beside the date, both from the `activity` filter.
- Dates read like Sat, 1 Mar 2025, and recent times like 2 h ago. The filters are in [`lib/format.py`](src/lib/format.py).
- Headings, labels, and buttons use Title Case; full sentences end with a period. Use Sign In, Sign Up, Sign Out, Save Changes, Delete, Cancel, and Try Again.
