import { existsSync } from "node:fs";

import * as Cloudflare from "@alchemy.run/cloudflare";
import * as Infisical from "@alchemy.run/infisical";
import * as Alchemy from "alchemy";
import * as Secrets from "alchemy/Secrets";
import { Stack } from "alchemy/Stack";
import { passphraseEncryption } from "alchemy/State/PassphraseEncryption";
import * as Config from "effect/Config";
import * as ConfigProvider from "effect/ConfigProvider";
import * as Effect from "effect/Effect";
import * as Layer from "effect/Layer";
import * as Redacted from "effect/Redacted";

const workerName = "ecoprimers";
const productionStage = "production";
const infisicalProject = "ecoprimers";
const domain = "ecoprimers.dennise.me";
const title = "Eco Primers";
// The address the app sends email from.
const senderEmail = "app@dennise.me";

// Cloudflare's documented Turnstile test keys: the widget always passes and works on any hostname. Every stage other
// than production uses them, so `alchemy dev` and test stages need no real widget.
const turnstileTestSiteKey = "1x00000000000000000000AA";
const turnstileTestSecretKey = "1x0000000000000000000000000000000AA";

// Rate limit namespaces for this app are 1400 to 1499. Test stages count apart from production.
const rateLimitNamespaces = { production: 1400, other: 1410 };

/**
 * Derives every resource name from `workerName`: the app Worker, database, and bucket are `ecoprimers`. Every other
 * stage appends its own name, so `ecoprimers` becomes `ecoprimers-staging`. Names only allow lowercase letters, digits,
 * and hyphens, so `dev_dennise` becomes `dev-dennise`.
 */
const names = Effect.gen(function* () {
  const { stage } = yield* Stack;
  const suffix = stage === productionStage ? "" : `-${stage.toLowerCase().replace(/[^a-z0-9-]+/g, "-")}`;
  return (resource?: string) => `${workerName}${resource ? `-${resource}` : ""}${suffix}`;
});

const secret = (key: string) => Config.Redacted(key);

/** Resources that hold data or state are protected in production, so a replacing edit or a destroy fails at plan time. */
const protectProduction = Alchemy.RemovalPolicy.protect(Effect.map(Stack, ({ stage }) => stage === productionStage));

export const Database = Effect.gen(function* () {
  const { stage } = yield* Stack;
  const name = yield* names;
  return yield* Cloudflare.D1.Database("Database", {
    name: name(),
    migrations: "./migrations",
    // Production keeps its own content; every other stage starts with the demo events, products, and tasks.
    importFiles: stage === productionStage ? [] : ["./scripts/seed.sql"],
  }).pipe(protectProduction);
});

export const Bucket = Effect.gen(function* () {
  const name = yield* names;
  return yield* Cloudflare.R2.Bucket("Bucket", { name: name() }).pipe(protectProduction);
});

export const App = Effect.gen(function* () {
  const { stage } = yield* Stack;
  const name = yield* names;
  const production = stage === productionStage;
  const development = process.env.ALCHEMY_DEV === "true";
  // Production keeps its custom domain and never resolves to `workers.dev`. Every other stage uses the URL the Worker is
  // served at, which is `workers.dev` when deployed and the local server under `alchemy dev`.
  const url = production ? `https://${domain}` : Cloudflare.Worker.URL;
  // `alchemy dev` and deployed test stages say which they are, so their OpenRouter requests and emails are told apart
  // from production's.
  const sender = production ? title : `${title} (${development ? "Development" : "Preview"})`;
  // Production gets its own widget, whose keys never leave Cloudflare and Alchemy's encrypted state. The widget
  // covers subdomains, so it only lists the app's domain.
  const turnstile = production
    ? yield* Cloudflare.Turnstile.Widget("Turnstile", { name: name(), domains: [domain], mode: "managed" })
    : undefined;
  const namespace = production ? rateLimitNamespaces.production : rateLimitNamespaces.other;
  const database = yield* Database;
  const bucket = yield* Bucket;
  return yield* Cloudflare.Worker("App", {
    name: name(),
    // A Python Worker: Alchemy uploads the `.py` files under `src/` and the packages `just build` vendors into
    // `src/python_modules`. See decision 0003.
    main: "./src/worker.py",
    // This date selects Python 3.14; `scripts/vendor.py` targets the same version.
    compatibility: { date: "2026-10-01" },
    // A request for a file in `public` is served by the asset layer and never starts Python; every other request
    // reaches Flask.
    assets: { directory: "./public" },
    // Edge hits skip the Worker. Only `/assets/<id>` sends a public `Cache-Control`, and its content never changes; every
    // other response says `no-store`, because the cache keeps a response without the header for two hours. Versions do not
    // share entries, so a deployed fix takes effect at once: a zone purge cannot clear this cache.
    cache: { enabled: true, crossVersionCache: false },
    // Production is served only on its custom domain; other stages use their workers.dev URL.
    domain: production ? domain : undefined,
    workersDev: !production,
    dev: { port: 3000 },
    observability: {
      enabled: true,
      logs: { enabled: true, invocationLogs: true },
      traces: { enabled: true },
      issues: { enabled: true },
    },
    env: {
      // Google sign-in is off in local development, because its project is in production.
      GOOGLE_CLIENT_ID: development ? "" : secret("GOOGLE_CLIENT_ID"),
      GOOGLE_CLIENT_SECRET: development ? "" : secret("GOOGLE_CLIENT_SECRET"),
      NEWS_API_KEY: secret("NEWS_API_KEY"),
      OPENROUTER_API_KEY: secret("OPENROUTER_API_KEY"),
      OPENROUTER_MODEL: secret("OPENROUTER_MODEL"),
      OPENROUTER_REFERER: url,
      OPENROUTER_TITLE: sender,
      OPENWEATHER_API_KEY: secret("OPENWEATHER_API_KEY"),
      RESEND_API_KEY: secret("RESEND_API_KEY"),
      RESEND_FROM_EMAIL: senderEmail,
      RESEND_FROM_NAME: sender,
      SECRET_KEY: secret("SECRET_KEY"),
      TURNSTILE_SECRET_KEY: turnstile?.secret ?? Redacted.make(turnstileTestSecretKey),
      TURNSTILE_SITE_KEY: turnstile?.sitekey ?? turnstileTestSiteKey,

      DATABASE: database,
      BUCKET: bucket,
      // Throttle sign-in, sign-up, and password resets by client IP and by the account they target.
      AUTH_ACCOUNT_LIMIT: Cloudflare.RateLimit("AUTH_ACCOUNT_LIMIT", {
        namespaceId: namespace + 1,
        simple: { limit: 5, period: 60 },
      }),
      AUTH_IP_LIMIT: Cloudflare.RateLimit("AUTH_IP_LIMIT", {
        namespaceId: namespace,
        simple: { limit: 10, period: 60 },
      }),
      // Caps what one user can spend on OpenRouter with the assistant, task checks, and dashboard recommendations.
      AI_LIMIT: Cloudflare.RateLimit("AI_LIMIT", {
        namespaceId: namespace + 2,
        simple: { limit: 10, period: 60 },
      }),
      // Sends one address at most one password reset email a minute.
      EMAIL_LIMIT: Cloudflare.RateLimit("EMAIL_LIMIT", {
        namespaceId: namespace + 3,
        simple: { limit: 1, period: 60 },
      }),
      // Caps how fast one user can publish posts, comments, and messages.
      PUBLISH_LIMIT: Cloudflare.RateLimit("PUBLISH_LIMIT", {
        namespaceId: namespace + 4,
        simple: { limit: 30, period: 60 },
      }),
      // Fans direct messages out to WebSockets. The class is `Room` in `src/lib/room.py`.
      ROOMS: Cloudflare.DurableObject("Room"),
    },
  }).pipe(protectProduction);
});

export default Alchemy.Stack(
  "EcoPrimers",
  {
    providers: Cloudflare.providers(),
    // The app's secrets come from Infisical: `prod` for production and `dev` for every other stage. Outside production,
    // a local `.env` overrides the values it lists, and replaces Infisical for someone without access to it. The shell
    // comes first, so it only fills in what the sources lack, such as the deployment credentials.
    secrets: ({ stage }) => {
      const infisical = Infisical.Secrets({
        project: infisicalProject,
        environment: stage === productionStage ? "prod" : "dev",
      });
      if (stage === productionStage || !existsSync(".env")) return [Secrets.ProcessEnv(), infisical];
      const optional = infisical.layer.pipe(
        Layer.catch((error) =>
          ConfigProvider.layerAdd(
            Effect.logWarning(`${error instanceof Error ? error.message : String(error)} Using only \`.env\`.`).pipe(
              Effect.as(ConfigProvider.fromEnv({ env: {} })),
            ),
          ),
        ),
      );
      return [Secrets.ProcessEnv(), optional, Secrets.DotEnv()];
    },
    // `alchemy dev` keeps its state on this machine; deployed stages use the store that every project
    // shares, which the Denizen repository provisions, with secrets in state encrypted by `ALCHEMY_PASSWORD`.
    state:
      process.env.ALCHEMY_DEV === "true"
        ? Alchemy.localState()
        : Cloudflare.state({ workerName: "denizen-state", domain: "state.dennise.me" }).pipe(
            Layer.provide(Layer.orDie(passphraseEncryption({ passphrase: Config.Redacted("ALCHEMY_PASSWORD") }))),
          ),
  },
  Effect.gen(function* () {
    const app = yield* App;
    return { url: app.url };
  }),
);
