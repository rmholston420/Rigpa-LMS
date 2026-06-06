# JWT RS256 Upgrade Guide

Rigpa ships with **HS256** (HMAC-SHA256) as the default JWT algorithm.  
HS256 uses a single shared secret — acceptable for single-machine deployments.

For **production multi-machine deployments** (e.g., separate API servers and
background workers), upgrade to **RS256** (RSA-SHA256). RS256 uses an asymmetric
keypair: the private key signs tokens on the issuing machine only; the public key
verifies tokens on any consuming machine without ever exposing the signing secret.

---

## Generate the RSA Keypair

Run these commands **once** on the issuing machine (e.g., the auth service host):

```bash
# Generate a 4096-bit RSA private key
openssl genrsa -out private.pem 4096

# Derive the public key
openssl rsa -in private.pem -pubout -out public.pem
```

> Both files are listed in `.gitignore` (`*.pem`) — never commit them.

---

## Configure Rigpa

In your `.env` file on the **issuing machine**:

```env
JWT_ALGORITHM=RS256
# Paste the full PEM including header/footer, using \n for newlines:
SECRET_KEY="-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----"
```

On each **consuming machine** (workers, read-only services):

```env
JWT_ALGORITHM=RS256
SECRET_KEY="-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----"
```

> `rigpa.core.auth.jwt` uses `settings.secret_key` as the signing/verifying
> key. The `python-jose` library automatically detects RSA PEM format.

---

## Key Security Rules

| Rule | Rationale |
|---|---|
| Store `private.pem` **only** on the issuing machine | Exposure of the private key allows arbitrary token forgery |
| Distribute `public.pem` freely to consuming services | Public key cannot be used to forge tokens |
| Never commit either PEM file to git | Add `*.pem` to `.gitignore` (already done in Layer 8) |
| Rotate keys annually or after suspected compromise | Standard PKI hygiene |
| Use 4096-bit keys | 2048-bit is the minimum; 4096 provides long-term headroom |

---

## Rotation Procedure

1. Generate a new keypair (`private2.pem` / `public2.pem`).
2. Deploy `public2.pem` to all consuming machines.
3. Update `private.pem` on the issuing machine and restart it.
4. Old tokens (signed with the previous key) will begin rejecting immediately —
   plan a brief maintenance window or implement a key-ID (`kid`) header for
   zero-downtime rotation.

---

## Verify the Configuration

```bash
# Confirm the active algorithm at runtime
uv run python -c "from rigpa.core.config import settings; print(settings.jwt_algorithm)"

# Test encode/decode round-trip
uv run python - <<'EOF'
from rigpa.core.auth.jwt import create_access_token, decode_access_token
token = create_access_token("test-user")
payload = decode_access_token(token)
assert payload["sub"] == "test-user"
print("JWT round-trip OK:", payload)
EOF
```
