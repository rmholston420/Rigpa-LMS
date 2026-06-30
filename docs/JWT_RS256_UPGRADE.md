# JWT RS256 Upgrade Guide

Rigpa-v3 ships with **HS256** (HMAC-SHA256) as the default JWT algorithm.
HS256 uses a single symmetric secret shared by every service that issues or
verifies tokens.  This is safe for single-machine deployments where the secret
never leaves one host.

For **multi-machine production** deployments — where an issuing service and one
or more consuming services run on separate hosts — upgrade to **RS256**
(RSA-SHA256).  RS256 uses an asymmetric keypair: only the issuing machine holds
the private key; consuming machines hold only the public key.

---

## When to upgrade

| Deployment model | Recommended algorithm |
|---|---|
| Single host (dev, staging, single-server prod) | HS256 (default) |
| Multiple hosts / microservices | **RS256** |
| JWT verification offloaded to a gateway/proxy | **RS256** |

---

## 1 — Generate the RSA keypair

Run **once** on the issuing machine (the machine that signs tokens, typically
the backend API server):

```bash
# Generate 4096-bit RSA private key
openssl genrsa -out private.pem 4096

# Extract the public key
openssl rsa -in private.pem -pubout -out public.pem

# Verify the keypair is well-formed
openssl rsa -in private.pem -check -noout
```

> **Security:** `private.pem` must **never** leave the issuing machine.
> Do not commit it to git.  Add it to `.gitignore` immediately.

---

## 2 — Distribute the public key

Copy `public.pem` to every consuming machine (services that verify tokens
but never issue them).  This file is safe to distribute — it contains no
secret material.

Suggested location on each consuming host:

```bash
/etc/rigpa/jwt/public.pem    # systemd / Podman host
```

---

## 3 — Configure `.env`

### On the issuing machine

```env
# .env on the token-issuing host
JWT_ALGORITHM=RS256
SECRET_KEY=/etc/rigpa/jwt/private.pem
```

### On consuming machines

```env
# .env on each token-consuming host
JWT_ALGORITHM=RS256
SECRET_KEY=/etc/rigpa/jwt/public.pem
```

`core/auth/jwt.py` reads `settings.secret_key` as the key material for both
signing and verification.  `python-jose` accepts PEM strings directly.  If you
store the path rather than the raw PEM, add a `@field_validator` in
`core/config.py` to read the file:

```python
@field_validator("secret_key", mode="before")
@classmethod
def load_pem_if_path(cls, v: str) -> str:
    p = Path(v)
    if p.exists() and p.suffix == ".pem":
        return p.read_text()
    return v
```

---

## 4 — Verify the change

```bash
# Confirm algorithm in the running app
curl -s http://localhost:8000/api/v1/auth/login \
     -H 'Content-Type: application/json' \
     -d '{"email":"admin@rigpa_lms.local","password":"dev-password"}' \
  | python3 -c "
import sys, json, base64
tok = json.load(sys.stdin)['access_token']
header = base64.b64decode(tok.split('.')[0] + '==').decode()
print(header)
"
# Expected: {"alg":"RS256","typ":"JWT"}
```

---

## 5 — Key rotation

Rotate keys without downtime using a brief overlap period:

1. Generate a new keypair (`private2.pem` / `public2.pem`).
2. Add `public2.pem` to consuming services **before** switching the issuer.
3. Update the issuer to sign with `private2.pem`.
4. Wait for all tokens signed with the old key to expire
   (`ACCESS_TOKEN_EXPIRE_MINUTES` × token lifetime margin).
5. Remove the old public key from consuming services.

Rigpa's `decode_access_token` accepts a list of algorithms — extend it to
try multiple keys during rotation if needed.

---

## 6 — Files never to commit

Add to `.gitignore`:

```gitignore
# JWT private key material
private.pem
*.key
```

---

## Reference: relevant source files

| File | Role |
|---|---|
| `backend/src/rigpa_lms/core/auth/jwt.py` | `create_access_token`, `decode_access_token`, `extract_subject` — all via `python-jose` |
| `backend/src/rigpa_lms/core/auth/middleware.py` | `JWTMiddleware` — extracts `Authorization: Bearer` header, calls `decode_access_token` |
| `backend/src/rigpa_lms/core/config.py` | `Settings.jwt_algorithm`, `Settings.secret_key`, `Settings.access_token_expire_minutes` |
