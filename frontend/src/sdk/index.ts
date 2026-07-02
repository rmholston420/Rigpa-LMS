// frontend/src/sdk/index.ts
//
// Slice 2.9 — Public SDK surface.
//
// All plugin frontends and the kernel shell MUST import from `@sdk`. Never
// import from `./schema` or `./client` directly outside this file.

export {
  createRigpaClient,
  type RigpaClient,
  type RigpaClientOptions,
} from "./client";

export type { components, paths, operations, webhooks } from "./schema";

// String enums are emitted as real `enum` values by openapi-typescript, so
// they must be re-exported as values (not just types) for consumers that
// need to reference members (e.g. `ResearchStatus.completed`). Additive
// surface only — the generated `schema.ts` contract is untouched.
export { ResearchStatus, ResolutionStrategy } from "./schema";
