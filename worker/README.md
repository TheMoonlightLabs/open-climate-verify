# Opt-in Climate Verification Certificate Worker

Zero-dependency Cloudflare Worker (`climate_cert_worker.js`) that turns `open-climate-verify` JSON reports into SHA-256 / HMAC-signed verification certificates, with **opt-in** monetization via:

1. **x402 (HTTP 402)** — Base Sepolia / Base Mainnet USDC micropayments
2. **Stripe Billing Meter Events** — usage-based USD billing for enterprise customers

The local `climate_verify` Python CLI is completely untouched and remains 100% free and offline-capable.

## Endpoints

- `GET /health` — returns service status and active billing mode (`free_open`, `x402`, or `stripe_metered`).
- `POST /v1/certificate` — validates an `open-climate-verify` report (`metric`, `entity`, `source_a`, `source_b`, `comparisons`, `passed`) and returns a signed certificate JSON.

## Owner Handoff (Environment Variables & Secrets)

By default, all billing flags are **off** (`free_open` mode). A human operator can enable live billing with `wrangler secret put`:

```bash
# Optional: HMAC-SHA256 certificate signing key
wrangler secret put CERT_SIGNING_SECRET

# Option A: Enable x402 HTTP-402 USDC gating
# Set X402_ENABLED="true" in wrangler.toml [vars]
wrangler secret put PAY_TO_ADDRESS          # Your 0x... Base wallet address
# Optional overrides: X402_NETWORK (default eip155:84532), X402_PRICE_ATOMIC (default 10000 = $0.01 USDC)

# Option B: Enable Stripe Billing Meter Events
wrangler secret put STRIPE_SECRET_KEY       # sk_live_... or sk_test_...
# Set STRIPE_METER_EVENT_NAME="climate_cert_issued" in wrangler.toml [vars]
```

## Testing Locally

```bash
node --test worker/test_climate_cert_worker.mjs
```
