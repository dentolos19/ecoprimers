<img alt="Eco Primers" src="banner.png">

---

Eco Primers is a gamified sustainability community that rewards people for eco-friendly habits. Members join green events, complete tasks verified by AI from a photo, earn points to redeem for rewards, and share their progress with each other.

It is a server-rendered Flask app with small TypeScript client scripts, deployed as a Cloudflare Python Worker with D1 for data and R2 for uploads.

## Features

- **Events**: Browse green events, sign up, and withdraw.
- **Tasks**: Submit a photo for a task and earn points when an AI model approves it.
- **Rewards**: Redeem points for reward products and export point transactions to Excel.
- **Community**: Post, comment, like, save, and follow other members.
- **Messaging**: Send direct messages with real-time delivery over WebSockets.
- **Chatbot**: Ask an AI assistant for sustainability tips.
- **Administration**: Manage users, events, tasks, products, and transactions with engagement analytics.

## Tech Stack

- [Flask](https://flask.palletsprojects.com) for routing and server-rendered Jinja templates.
- [Bootstrap](https://getbootstrap.com) for layout, components, and theming.
- [SQLAlchemy](https://www.sqlalchemy.org) for the data models, on [Cloudflare D1](https://developers.cloudflare.com/d1).
- [Cloudflare Workers](https://developers.cloudflare.com/workers) for hosting, with [R2](https://developers.cloudflare.com/r2) for uploads and a Durable Object for real-time messaging.
- [Alchemy](https://alchemy.run) for deploying the Cloudflare resources, and [Infisical](https://infisical.com) for secrets.
- [OpenRouter](https://openrouter.ai) for task verification, the chatbot, and admin recommendations.
- [Bun](https://bun.sh) for bundling, linting, formatting, and type-checking the TypeScript client.
- [uv](https://docs.astral.sh/uv), [Ruff](https://docs.astral.sh/ruff), and [ty](https://docs.astral.sh/ty) for Python dependencies, linting, formatting, and type checking.

## Getting Started

### Prerequisites

- [Bun](https://bun.sh) 1.4 or newer
- [uv](https://docs.astral.sh/uv) with Python 3.12 or newer
- [Just](https://just.systems)
- [Docker](https://www.docker.com), only for `just secure`

### Setup

1. Install dependencies and build the client and Worker packages.

   ```sh
   just setup
   ```

2. Connect Alchemy to the `ecoprimers` project in Infisical. Without Infisical access, copy `.env.template` to `.env` and fill in the keys instead.

   ```sh
   bunx alchemy profile edit --add Infisical
   ```

3. Start the app and open `http://localhost:3000`. D1, R2, and the Durable Object all run on this machine.

   ```sh
   just start
   ```

## Documentation

- [Agent Instructions](AGENTS.md)
- [Product Specifications](PRODUCT.md)
- [Design System](DESIGN.md)
- [Documentation Guidelines](docs/README.md)
- [Local Development](docs/guides/development.md)
- [Deployment](docs/guides/deployment.md)
- [Security Checks](docs/guides/security-checks.md)

## License

Licensed under the [MIT License](LICENSE).
