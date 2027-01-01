environment := ""
stage := if environment == "" { "production" } else { environment }
client := "src/client/base.ts src/client/chat.ts src/client/community.ts src/client/dashboard.ts src/client/messages.ts src/client/rewards.ts src/client/theme.ts src/client/transaction-dashboard.ts"
bundle := "bun build " + client + " --root src/client --outdir public/static/js --target browser --format esm"

setup: && build
    bun install --frozen-lockfile
    uv sync --frozen

start: build
    uv run --script scripts/development.py {{ quote(bundle + " --watch") }} "bun x alchemy dev"

build:
    {{ bundle }}
    uv run python scripts/vendor.py

check:
    bun lint --fix && bun fmt && bun check --no-script
    uv run ruff check --fix && uv run ruff format && uv run ty check

test:
    PYTHONPATH=src uv run python -m unittest discover -s tests

secure:
    uv run --script scripts/security.py

plan *args: build
    bun x alchemy plan --stage {{ quote(stage) }} {{ args }}

drift *args: setup
    bun x alchemy drift --stage {{ quote(stage) }} --no-input {{ args }}

deploy *args: setup
    bun x alchemy deploy --stage {{ quote(stage) }} {{ args }}

destroy *args:
    uv run --script scripts/infrastructure.py destroy --stage {{ quote(environment) }} {{ args }}
