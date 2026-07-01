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
