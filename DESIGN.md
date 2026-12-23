# Design System

## Framework

- Pages are server-rendered Jinja templates in [`src/templates/`](src/templates/), all extending [`base.html`](src/templates/base.html).
- Bootstrap 5.3 provides the layout, components, and utilities, loaded from a CDN with Bootstrap Icons and Font Awesome icons.
- Client behavior lives in TypeScript under [`src/client/`](src/client/), bundled by Bun into `public/static/js/`. Chart.js renders dashboard charts, and Marked with DOMPurify renders Markdown in chat, messages, and dashboard recommendations.

## Styling

- Custom styles live in [`public/static/css/`](public/static/css/). Prefer Bootstrap classes and add custom CSS only when Bootstrap has no equivalent.
- `base.css` defines the full-height app shell, the admin layout, the `split` and card grids, 40px touch targets on small screens, and reduced motion. `utilities.css` defines layered containers, `messages.css` the messaging layout, and `fun.css` decorative backgrounds.
- No custom color, font, or radius tokens are defined; the Bootstrap defaults apply.

## Theming

- `<html>` always has `data-bs-theme` set to `light` or `dark`. It follows the system until the member picks a theme in the account menu, which the session remembers. A small script in `base.html` applies the system theme before the page paints.
- Write dark overrides as `[data-bs-theme="dark"]` rules next to the light ones.

## Layout

- The app shell is a full-height column with the navigation bar on top and a scrollable body.
- The navigation bar is a responsive Bootstrap navbar on `bg-secondary-subtle` that collapses on small screens.
- Admin pages extend [`admin/base.html`](src/templates/admin/base.html), which adds a narrow icon sidebar with tooltips.
- Content is built mostly from cards, forms, list groups, and flex utilities.
- Every page ends with a slim notice that the app is a concept, not for use in real situations. It is the last row of the app shell, so it never covers content.

## Components

- Shared partials and macros live in [`src/templates/components/`](src/templates/components/). Build forms from `forms.html` (`field`, `area`, `image`, `actions`), sign-in pages from `auth.html`, and admin pages from `admin.html`.
- Flash messages render as Bootstrap toasts bordered with the message category color. Client code creates matching toasts with [`toast.ts`](src/client/toast.ts).
- A form with `data-confirm`, `data-confirm-title`, and `data-confirm-action` asks in the shared dialog before it is submitted. Use it for every destructive action; admin deletions ask for the item's name on their own page instead.
- Submitting a form disables its button and shows a spinner, both from [`base.ts`](src/client/base.ts).

## Conventions

- Each page sets the `title` block and has one `h1` and one primary action.
- Every field has a visible label. Icon-only buttons have an `aria-label`, and decorative images an empty `alt`.
- Lists and feeds have an empty state, and data loaded by scripts has loading and error states with Try Again.
- Headings, labels, and buttons use Title Case; full sentences end with a period. Use Sign In, Sign Up, Sign Out, Save Changes, Delete, Cancel, and Try Again.
