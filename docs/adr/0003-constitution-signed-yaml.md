# ADR-003 — Constitution as signed versioned doc under domains/governance/constitution/

**Status:** Ratified 2026-06-29; amended by ADR-006 (EdDSA keypair separation).

**Decision:** The S5 user constitution lives as a versioned YAML + Markdown document
tree, rendered from GUTOE axioms, edited via the Magi UI, and JWT-signed by the user
on every amendment.

**Layout:**

```
backend/src/rigpa/domains/governance/constitution/
├── current.yaml                  # symlink → versions/v0007.yaml
├── versions/
│   ├── v0001.yaml
│   ├── v0001.md
│   ├── v0001.sig
│   └── ...
├── amendments/
└── schema.json
```

**Consequences:**

- New core domain submodule `domains/governance/constitution/` with service, router,
  and JWS verifier ships in Phase 10, which it gates.
- Constitution amendments emit `governance.constitution.amended` on the event bus.
- An unsigned amendment is rejected at the router, not the service layer.
- ADR-006 amendment: the JWS keypair for the constitution is a separate EdDSA keypair
  held by the user; it is NOT the same as the HS256 JWT session-token secret.
- ADR-021 amendment: the constitution gains a Cedar policy section governing agent
  tool-access at runtime.
- ADR-023 amendment: optional YubiKey-backed Ed25519 signing path documented in
  `docs/CONSTITUTION_HARDWARE_KEYS.md`; software signer ships first in Phase 10.

**Source:** Rigpa-LMS-Integration-Plan.md §10 (ADR-003), ratified 2026-06-29.
