# Product Specifications

## Purpose

Eco Primers encourages sustainable, eco-friendly habits by rewarding people for taking part in green events and tasks, and by giving them a community to share progress and tips.

## Users

- **Members**: Sign up with email and password or Google, take part in events and tasks, earn and spend points, and interact with other members.
- **Administrators**: Manage users, events, tasks, reward products, and transactions, and review engagement analytics.

## Core Features

- **Accounts**: Email sign-up and sign-in, Google sign-in, a return to the page a visitor asked for once they sign in, password reset with a link sent by email through Resend, and editable profiles with followers. Only the owner sees their email address and birthday.
- **Home**: Visitors see how points work. Members see their points, the next reward, today's tasks, and their events.
- **Events**: Browse upcoming and past events, view details, sign up, and withdraw. Sign-up closes when the event's date has passed.
- **Tasks and points**: Members submit a photo for a task, an AI model checks it against the task's criteria, and approved tasks award points. Each task rewards a member once a day, counted in Singapore time (UTC+8), and each photo earns points once, whoever sends it.
- **Rewards**: Members redeem points for reward products, protected by Cloudflare Turnstile.
- **Transactions**: Members view their point transactions, see a transaction dashboard, and export transactions to an Excel file.
- **Community**: Members create, edit, delete, like, comment on, save, and share posts, and follow other members. Each member can publish 30 posts, comments, shares, and messages a minute.
- **Messaging**: Direct messages between members with real-time delivery over WebSockets, message search, and restoring deleted messages.
- **Assistant**: Eco Bot, an AI assistant that gives sustainability tips.
- **News and weather**: Environmental news from NewsAPI and current weather from OpenWeather. When one is down, only its own section says so.
- **Donations**: A donation form that accepts amounts from S$0.50 to S$999,999.00 and shows a thank-you message. The page says that nothing is charged.
- **Administration**: A dashboard with engagement analytics and AI-generated recommendations, plus create, edit, and delete pages for users, events, tasks, and products. Transactions can be viewed and deleted, which leaves the member's points as they are. Administrators cannot delete their own account or remove their own role.
- **Dates**: Every date and time is in Singapore time (UTC+8), wherever the member is.
- **Themes**: Light and dark follow the system, and members can pick one for their session.

## Scope

- Routes are defined in [`src/routes.py`](src/routes.py) and [`src/routing/`](src/routing/), and data models in [`src/lib/models.py`](src/lib/models.py).
- AI features use OpenRouter with the prompts in [`src/prompts/`](src/prompts/).
- Uploaded images are stored in Cloudflare R2 and limited to PNG, JPEG, and GIF up to 8 MB. The location and other metadata of PNG and JPEG photos are removed first.

### Out of Scope

- Donations do not process payments; the form only validates the amount and thanks the member.
- The Worker does not decode, transform, or encode uploaded images. See the [Cloudflare guide](docs/guides/cloudflare.md#image-uploads).
