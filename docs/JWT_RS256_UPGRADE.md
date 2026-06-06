# JWT RS256 Upgrade Guide

> **Status:** Production readiness documentation for multi-machine Rigpa-v3 deployments.
> Default dev configuration uses HS256 with a symmetric secret. Upgrade to RS256 before any
> multi-node or public-facing deployment.

## Why RS256 over HS256

| | HS256 | RS256 |
|---|---|---|  
| Key type | Symmetric (shared secret) | Asymmetric (RSA keypair) |
| Verification | Every machine needs the secret | Only public key needed to verify |
| Issuance | Any machine with the secret can issue tokens | Only the machine with the private key can issue |
| Risk if key leaks | Full compromise on all machines | Only issuer compromised |
| Production suitability | Single-machine / dev only | Required for multi-machine / public |

## Generating the RSA Keypair

```bash
# Generate 4096-bit RSA private key
openssl genrsa -out private.pem 4096

# Extract the public key
openssl rsa -in private.pem -pubout -out public.pem
```

Store `private.pem` **only on the issuing machine** (the Rigpa backend that signs tokens).
Distribute `public.pem` to all consuming machines (API gateways, worker nodes, etc.).

## Configuring Rigpa-v3

In `.env` on the **issuing machine**:

```bash
JWT_ALGORITHM=RS256
JWT_PRIVATE_KEY_PATH=/run/secrets/rigpa_jwt_private.pem
JWT_PUBLIC_KEY_PATH=/run/secrets/rigpa_jwt_public.pem
# Remove JWT_SECRET_KEY when using RS256
```

On **verifying-only machines** (no token issuance):

```bash
JWT_ALGORITHM=RS256
JWT_PUBLIC_KEY_PATH=/run/secrets/rigpa_jwt_public.pem
# Never set JWT_PRIVATE_KEY_PATH on verifier-only nodes
```

## Podman Secrets Integration

```bash
# Create Podman secret for the private key (issuer machine only)
podman secret create rigpa_jwt_private private.pem

# Reference in Quadlet .container file
[Container]
Secret=rigpa_jwt_private,type=mount,target=/run/secrets/rigpa_jwt_private.pem
```

## Key Rotation

1. Generate a new keypair with a new `kid` (key ID).
2. Deploy the new public key alongside the old one (support both `kid` values).
3. Begin issuing tokens with the new private key.
4. After all old tokens expire (or `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` passes), remove the old public key.
5. Update `JWT_PRIVATE_KEY_PATH` to the new key.

## Security Checklist

- [ ] `private.pem` is **never committed to git** (`.gitignore` covers `*.pem`)
- [ ] `private.pem` is **never in a container image layer**
- [ ] `public.pem` is safe to distribute and store in version control if needed
- [ ] Token expiry (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`) is set to `≤15` minutes in production
- [ ] Refresh tokens use separate long-lived asymmetric keys
- [ ] `JWT_ALGORITHM=RS256` is set in production `.env`
- [ ] Dev `.env.template` uses `HS256` with a placeholder secret (never a real key)
