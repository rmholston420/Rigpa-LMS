# Constitution Hardware Keys — YubiKey Optional Path (ADR-023)

The constitution is signed with Ed25519 per ADR-006 / ADR-006a. The default
signer reads its private key from disk under the operator's control. This
document describes the **optional** hardware-key path for operators who
want their constitution-signing key to live on a YubiKey rather than on the
filesystem.

ADR-023 is explicit: hardware keys are **optional**. The software signer
remains the canonical Phase 1 surface; the YubiKey path is a hardening
upgrade for operators who want one.

---

## When to use this path

Choose YubiKey signing if **any** of the following is true:

- The signing key would otherwise live on a machine that other users can
  access (shared dev box, lab workstation).
- You want the signing key to be unexportable by design.
- Your threat model includes adversaries with code-execution on the host
  but no physical access to the operator's YubiKey.

If the host is single-user and physically secured, the filesystem signer
is fine. Do not over-engineer.

---

## Supported hardware

- YubiKey 5 series (5, 5C, 5Ci, 5 NFC) with firmware ≥ 5.2.3 supporting
  the **OpenPGP applet with Ed25519**.
- YubiKey 5 FIPS series (same firmware floor).
- Any FIDO2 / PIV token capable of Ed25519 signing should also work, but
  only YubiKey is officially exercised by Rigpa-LMS test scripts.

---

## One-time setup

1. **Generate an Ed25519 key on the YubiKey OpenPGP applet.**
   The key MUST be generated *on* the device, never imported. This is
   what makes it unexportable.

   ```bash
   gpg --card-edit
   # Inside gpg shell:
   admin
   generate
   # Choose: (12) ECC (sign), (1) Curve 25519 (ed25519)
   # Set a passphrase the YubiKey applet will require on each touch.
   quit
   ```

2. **Export the public key** in OpenSSH / raw form so Rigpa-LMS can
   verify signatures without the device:

   ```bash
   gpg --export-ssh-key <YUBIKEY_KEY_ID> > constitution/pubkey.yubikey.pem
   ```

   Commit `constitution/pubkey.yubikey.pem`. Never commit, export, or
   back up the *private* key — it does not exist outside the YubiKey.

3. **Configure the Rigpa-LMS signer** to use the YubiKey path. The
   constitution-signing CLI (Group H) accepts a `--signer=yubikey` flag
   and reads the device through `gpg-agent`. The default remains
   `--signer=software`.

   ```bash
   uv run python -m rigpa.governance.sign_constitution \
       --signer=yubikey \
       --key-id=<YUBIKEY_KEY_ID> \
       --in constitution/constitution.toml \
       --out constitution/constitution.sig
   ```

---

## Operational guidance

- Each constitution amendment requires a fresh YubiKey touch. There is no
  cached-PIN mode in the supported configuration; this is by design.
- Keep at least **two** YubiKeys provisioned with the same generated key
  (best done by generating on each device and recording both pubkeys, or
  by using `gpg --quick-add-key` on a securely-generated stub and
  transferring to two devices in a controlled environment). One lives on
  the operator; one in a safe-deposit box or equivalent.
- If a YubiKey is lost, rotate the constitution-signing key (ADR-006a §6).
  The old pubkey stays in the audit trail; new signatures use the new
  pubkey. Cedar policy reload (Phase 2+) treats both keys as valid for a
  documented grace window.
- `gpg-agent` must be running on the signing host. Containerised signers
  forward the agent socket; never copy the YubiKey USB device into a
  container — pass the agent socket instead.

---

## Verification

A YubiKey-signed constitution verifies with the same `verify_constitution`
code path as a software-signed one. The verifier reads
`constitution/pubkey.*.pem`, matches the signature's key id, and confirms
the Ed25519 signature over the JCS-canonicalised constitution payload.

```bash
uv run python -m rigpa.governance.verify_constitution \
    --in constitution/constitution.toml \
    --sig constitution/constitution.sig
```

No special flag is required at verify time; the verifier picks up any
`pubkey*.pem` file under `constitution/`.

---

## Recovery and rollback

- If the YubiKey is unavailable but operations must continue, the
  operator can temporarily switch back to `--signer=software` for the
  duration of the recovery window. This requires generating a new
  software key, registering its pubkey under `constitution/pubkey.recovery.pem`,
  and recording the switch in `governance/incidents/`.
- After recovery, rotate the software key away and return to the
  YubiKey-only path. Keep the incident record in `governance/incidents/`
  indefinitely.

---

## References

- ADR-006 — Constitution signing (Ed25519 + JCS)
- ADR-006a — JCS canonicalisation details
- ADR-021 — Cedar policy engine (consumes signed constitution)
- ADR-023 — YubiKey optional signing (this document)
- `backend/src/rigpa/governance/sign_constitution.py` — CLI implementation
- [YubiKey OpenPGP applet documentation](https://developers.yubico.com/PGP/)
