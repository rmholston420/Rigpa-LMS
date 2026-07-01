# Rigpa-LMS Frontend

Single React-TS shell for Rigpa-LMS. This directory currently contains only the
**generated TypeScript SDK pipeline** shipped in Phase 2 Slice 2.9. The React
kernel shell and per-plugin extension modules (ADR-010) arrive in Slice 2.8 /
Phase 9.

## Layout

```
frontend/
├── package.json          # rigpa-frontend, private workspace
├── tsconfig.json         # strict TS 5.7
├── vitest.config.ts
├── src/
│   └── sdk/              # ← generated + wrapper (Slice 2.9)
│       ├── schema.ts     # AUTO-GENERATED from openapi.json (do not edit)
│       ├── client.ts     # thin typed fetch client (openapi-fetch)
│       └── index.ts      # public re-exports
└── tests/
    └── sdk/
        └── coverage.test.ts   # asserts SDK ⊇ all knowsys routes
```

## SDK contract (ADR-010 + Slice 2.9)

- **`schema.ts` is generated** by `bash ../scripts/gen-ts-sdk.sh` (or `make
  gen-sdk` from the repo root). Never edit by hand — CI enforces
  `git diff --exit-code frontend/src/sdk/`.
- **`client.ts` is a thin typed wrapper** around
  [`openapi-fetch`](https://openapi-ts.dev/openapi-fetch/). No hand-rolled
  per-route functions; the generic `createClient<paths>()` gives full
  type-safety over every route in `openapi.json`.
- **`index.ts` re-exports** `createClient`, the `paths` and `components`
  types, and a factory `createRigpaClient(baseUrl)` for consumers.
- **All plugin frontends MUST import from `@sdk`.** No raw `fetch` or `axios`
  in `src/plugins/**` — this is enforced socially in Slice 2.9 and by lint in
  Slice 2.8.

## Commands

```bash
# from repo root
make gen-sdk              # regenerate frontend/src/sdk/schema.ts
make frontend-install     # npm ci
make frontend-typecheck   # tsc --noEmit
make frontend-test        # vitest run

# from frontend/
npm run gen-sdk
npm run typecheck
npm test
```

## Regeneration flow

1. `scripts/gen-ts-sdk.sh` boots the backend in-process via
   `TestClient(app)` (running the lifespan so plugin routers mount), captures
   `app.openapi()` to a temporary file, and pipes it through
   `openapi-typescript` into `src/sdk/schema.ts`.
2. If in-process boot fails (e.g. required env not set), the script falls
   back to a live `uvicorn` on a random port, `curl`s `/openapi.json`, and
   tears the server down.
3. The generated file is deterministic and committed to the repo. CI runs
   `make gen-sdk && git diff --exit-code frontend/src/sdk/` to fail any PR
   that changes routes without regenerating the SDK.
