<img alt="Eco Primers" src="docs/banner.png">

[![Website: ecoprimers.dennise.me](https://img.shields.io/badge/Website-ecoprimers.dennise.me-5fa845?style=flat-square)](https://ecoprimers.dennise.me)

---

Eco Primers is a sustainability community that rewards greener habits. Members join events, complete tasks, and earn points to redeem for rewards.

> [!NOTE]
> This is a concept project and is not for use in real situations.

<img alt="The Eco Primers home page" src="docs/demo.png">

## Features

- **Events**: Find green events and sign up.
- **Tasks**: Submit a photo, checked by AI, to earn points.
- **Rewards**: Redeem points for products.
- **Community**: Post, comment, and follow other members.
- **Messaging**: Chat with members in real time.
- **Chatbot**: Ask for sustainability tips.

## Development

You need:

- [Bun](https://bun.sh) 1.5 or newer
- [uv](https://docs.astral.sh/uv) with Python 3.12 or newer
- [Just](https://just.systems)

```sh
just setup
just start
```

Then open http://localhost:3000.

Secrets come from Infisical or a `.env` file. Set them up first by following [Local Development](docs/guides/development.md).

## Documentation

- [Local Development](docs/guides/development.md)
- [Deployment](docs/guides/deployment.md)
- [Security Checks](docs/guides/security-checks.md)
- [Agent Instructions](AGENTS.md)

## License

Licensed under the [MIT License](LICENSE).
