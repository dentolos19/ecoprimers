# Product Specifications

## Purpose

Eco Primers encourages sustainable, eco-friendly habits by rewarding people for taking part in green events and tasks, and by giving them a community to share progress and tips.

## Users

- **Members**, who take part in events and tasks, earn and spend points, and interact with each other.
- **Administrators**, who manage the content and members, and review engagement.

## Core Features

- **Accounts**: Members sign up and sign in with email or Google, return to the page they asked for, reset their password with a link sent by email, and edit a profile with followers. Only the owner sees their email address and birthday.
- **Home**: Visitors see how points work. Members see their points, the next reward, today's tasks, and their events.
- **Events**: Browse upcoming and past events, view details, sign up, and withdraw. Sign-up closes when the event's date has passed.
- **Tasks and Points**: Members submit a photo for a task, an AI model checks it against the task's criteria, and approved tasks award points. Each task rewards a member once a day, counted in Singapore time (UTC+8), and each photo earns points once, whoever sends it.
- **Rewards**: Members redeem points for reward products, protected by Cloudflare Turnstile.
- **Transactions**: Members see their point transactions, a dashboard of them, and an Excel export.
- **Community**: Members create, edit, delete, like, comment on, save, and share posts, and follow other members. Each member can publish 30 posts, comments, shares, and messages a minute.
- **Messaging**: Direct messages between members with real-time delivery over WebSockets, message search, and restoring deleted messages.
- **Assistant**: Eco Bot, an AI assistant that gives sustainability tips.
- **News and Weather**: Environmental news from NewsAPI and current weather from OpenWeather. When one is down, only its own section says so.
- **Donations**: A donation form that accepts amounts from S$0.50 to S$999,999.00 and shows a thank-you message. The page says that nothing is charged.
- **Administration**: A dashboard with engagement analytics and AI-generated recommendations, plus create, edit, and delete pages for users, events, tasks, and products. Transactions can be viewed and deleted, which leaves the member's points as they are. Administrators cannot delete their own account or remove their own role.
- **Dates**: Every date and time is in Singapore time (UTC+8), wherever the member is.
- **Themes**: Light and dark follow the system, and members can pick one for their session.

## Scope

- Uploaded images are PNG, JPEG, or GIF up to 8 MB. The location and other metadata of PNG and JPEG photos are removed first.
- Uploaded images are never resized or converted. See [Pillow Backports](docs/guides/development.md#pillow-backports).
- Donations do not process payments.
