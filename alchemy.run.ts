import { existsSync } from "node:fs";

import * as Cloudflare from "@alchemy.run/cloudflare";
import * as Infisical from "@alchemy.run/infisical";
import * as Alchemy from "alchemy";
import * as Secrets from "alchemy/Secrets";
import { Stack } from "alchemy/Stack";
import { passphraseEncryption } from "alchemy/State/PassphraseEncryption";
import * as Config from "effect/Config";
import * as Effect from "effect/Effect";
import * as Layer from "effect/Layer";

const workerName = "ecoprimers";
const productionStage = "production";
const infisicalProject = "ecoprimers";
const domain = "ecoprimers.dennise.me";

/**
 * Derives every resource name from `workerName`. Production keeps the Worker name deployed before Alchemy, so
 * adopting it keeps the live Worker and its `Room` Durable Objects, and every other stage appends its own name, so
 * `ecoprimers` becomes `ecoprimers-staging`. Names only allow lowercase letters, digits, and hyphens, so `dev_dennise`
 * becomes `dev-dennise`.
 */
const names = Effect.gen(function* () {
  const { stage } = yield* Stack;
  const suffix = stage === productionStage ? "" : `-${stage.toLowerCase().replace(/[^a-z0-9-]+/g, "-")}`;
  return (resource?: string) => `${workerName}${resource ? `-${resource}` : ""}${suffix}`;
});

const secret = (key: string) => Config.Redacted(key);

export const Database = Effect.gen(function* () {
  const { stage } = yield* Stack;
  const name = yield* names;
  return yield* Cloudflare.D1.Database("Database", {
    name: name(),
    migrations: "./migrations",
    // Production keeps its own content; every other stage starts with the demo events, products, and tasks.
    importFiles: stage === productionStage ? [] : ["./scripts/seed.sql"],
  });
});

export const Bucket = Effect.gen(function* () {
  const name = yield* names;
  return yield* Cloudflare.R2.Bucket("Bucket", { name: name() });
});

export const App = Effect.gen(function* () {
  const { stage } = yield* Stack;
  const name = yield* names;
  const production = stage === productionStage;
  return yield* Cloudflare.Worker("App", {
    name: name(),
    // A Python Worker: Alchemy uploads the `.py` files under `src/` and the packages `just build` vendors into
    // `src/python_modules`. See decision 0003.
    main: "./src/worker.py",
    // This date selects Python 3.14; `scripts/vendor.py` targets the same version.
    compatibility: { date: "2026-10-01" },
    // Every request reaches Flask first, which serves `/static` from the `ASSETS` binding.
    assets: { directory: "./public", runWorkerFirst: true },
    // Production is served only on its custom domain; other stages use their workers.dev URL.
    domain: production ? domain : undefined,
    workersDev: !production,
    dev: { port: 3000 },
    observability: {
      logs: { enabled: true, invocationLogs: true },
      traces: { enabled: true },
      issues: { enabled: true },
    },
    env: {
      GOOGLE_CLIENT_ID: secret("GOOGLE_CLIENT_ID"),
      GOOGLE_CLIENT_SECRET: secret("GOOGLE_CLIENT_SECRET"),
      NEWS_API_KEY: secret("NEWS_API_KEY"),
      OPENROUTER_API_KEY: secret("OPENROUTER_API_KEY"),
      OPENROUTER_MODEL: secret("OPENROUTER_MODEL"),
      OPENROUTER_REFERER: secret("OPENROUTER_REFERER"),
      OPENROUTER_TITLE: secret("OPENROUTER_TITLE"),
      OPENWEATHER_API_KEY: secret("OPENWEATHER_API_KEY"),
      RESEND_API_KEY: secret("RESEND_API_KEY"),
      RESEND_FROM_EMAIL: secret("RESEND_FROM_EMAIL"),
      RESEND_FROM_NAME: secret("RESEND_FROM_NAME"),
      SECRET_KEY: secret("SECRET_KEY"),
      TURNSTILE_SECRET_KEY: secret("TURNSTILE_SECRET_KEY"),
      TURNSTILE_SITE_KEY: secret("TURNSTILE_SITE_KEY"),

      DATABASE: yield* Database,
      BUCKET: yield* Bucket,
      // Fans direct messages out to WebSockets. The class is `Room` in `src/lib/room.py`.
      ROOMS: Cloudflare.DurableObject("Room"),
    },
  });
});

export default Alchemy.Stack(
  "EcoPrimers",
  {
    providers: Cloudflare.providers(),
    // The app's secrets come from Infisical: `prod` for production and `dev` for every other stage. Other stages
    // use a local `.env` instead when one exists, so someone without Infisical access can still run the app;
    // production never reads it. The shell comes first, so it only fills in what the source lacks, such as the
    // deployment credentials.
    secrets: ({ stage }) =>
      stage !== productionStage && existsSync(".env")
        ? [Secrets.ProcessEnv(), Secrets.DotEnv()]
        : [
            Secrets.ProcessEnv(),
            Infisical.Secrets({
              project: infisicalProject,
              environment: stage === productionStage ? "prod" : "dev",
            }),
          ],
    // `alchemy dev` keeps its state on this machine; deployed stages share one store in Cloudflare, a Durable
    // Object Worker named after the app, with secrets in state encrypted by `ALCHEMY_PASSWORD`.
    state:
      process.env.ALCHEMY_DEV === "true"
        ? Alchemy.localState()
        : Cloudflare.state({ workerName: `${workerName}-state` }).pipe(
            Layer.provide(Layer.orDie(passphraseEncryption({ passphrase: Config.Redacted("ALCHEMY_PASSWORD") }))),
          ),
  },
  Effect.gen(function* () {
    const app = yield* App;
    return { url: app.url };
  }).pipe(
    // Takes over resources deployed before Alchemy, keeping the live Worker, instead of failing on the conflict.
    Alchemy.AdoptPolicy.adopt(true),
  ),
);
