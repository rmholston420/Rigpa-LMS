# ADR-010 — Frontend extension contract

**Status:** Ratified 2026-07-01.

**Decision:** Each plugin contributes to the React-TS shell via a documented
extension contract. Plugins export a `RigpaFrontendPlugin` object; the kernel
shell registers routes, state slices, and design tokens through this single
interface.

```ts
export interface RigpaFrontendPlugin {
  name: string;                       // matches backend plugin name
  routes: Array<{
    path: string;                     // e.g. "/knowsys/notes/:id"
    label: string;                    // tab/menu label
    icon: string;                     // lucide-react icon name
    lazy: () => Promise<{ default: React.ComponentType }>;
  }>;
  stateNamespace: string;             // zustand slice key, must equal plugin name
  designTokens?: Record<string, string>; // optional CSS variable overrides
}
```

**Consequences:**

- One TypeScript SDK is generated from `openapi.json` at build time; all plugin
  UIs consume it. No hand-rolled API clients — every network call flows through
  the generated `paths` type and the shared `createRigpaClient` factory
  (ratified in Slice 2.9, PR #12).
- Design tokens live in `frontend/src/design/tokens.css` as CSS variables;
  plugins may override tokens within their own route subtree only. No global
  overrides from plugin code.
- State isolation: each plugin gets one Zustand slice keyed by
  `stateNamespace`, which must equal the plugin `name`. Cross-plugin state
  access goes through documented selectors only — no direct slice imports.
- Lazy chunks: every plugin route is code-split via `lazy: () => import(...)`
  so disabling a plugin removes its bundle from the built app.
- Icons: `icon` is a string naming a `lucide-react` export; the shell resolves
  it at render time. Plugins do not ship their own icon components for
  navigation.
- Phase 9 deliverable: ship the kernel shell + extension loader + generated
  SDK pipeline. Phase 2 (Knowsys) is the first consumer and lands the contract
  end-to-end in Slice 2.8.

**Source:** Rigpa-LMS-Integration-Plan.md §10 (ADR-010), ratified 2026-07-01.
