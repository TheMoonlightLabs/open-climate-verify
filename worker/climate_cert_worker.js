/**
 * Opt-in Cloudflare Worker for issuing signed climate verification certificates
 * from `open-climate-verify` JSON reports, with optional x402 (HTTP 402) and
 * Stripe Billing Meter Events monetization.
 *
 * Local CLI (`climate_verify`) is completely unaffected.
 */

const DEFAULT_NETWORK = "eip155:84532"; // Base Sepolia
const DEFAULT_USDC_SEPOLIA = "0x036CbD53842c5426634e7929541eC2318f3dCF7e";
const DEFAULT_FACILITATOR = "https://x402.org/facilitator";
const DEFAULT_PRICE_ATOMIC = "10000"; // 0.01 USDC (6 decimals)

function jsonResponse(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data, null, 2), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers":
        "Content-Type, PAYMENT-SIGNATURE, X-PAYMENT, X-Stripe-Customer-Id",
      ...extraHeaders,
    },
  });
}

function toHex(buffer) {
  return Array.from(new Uint8Array(buffer))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function canonicalStringify(value) {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return "[" + value.map(canonicalStringify).join(",") + "]";
  }
  const keys = Object.keys(value).sort();
  return (
    "{" +
    keys
      .map((k) => JSON.stringify(k) + ":" + canonicalStringify(value[k]))
      .join(",") +
    "}"
  );
}

async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return toHex(digest);
}

async function hmacSha256Hex(secret, text) {
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(text));
  return toHex(sig);
}

export function validateVerificationPayload(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return "Request body must be a JSON object";
  }
  const requiredStrings = ["metric", "entity"];
  for (const field of requiredStrings) {
    if (typeof body[field] !== "string" || !body[field].trim()) {
      return `Missing or invalid string field: ${field}`;
    }
  }
  if (!body.source_a || typeof body.source_a !== "object") {
    return "Missing or invalid object field: source_a";
  }
  if (!body.source_b || typeof body.source_b !== "object") {
    return "Missing or invalid object field: source_b";
  }
  if (!Array.isArray(body.comparisons)) {
    return "Missing or invalid array field: comparisons";
  }
  if (typeof body.passed !== "boolean") {
    return "Missing or invalid boolean field: passed";
  }
  return null;
}

export function buildPaymentRequired(env, resourceUrl) {
  const payTo = (env.PAY_TO_ADDRESS || "").trim();
  const requirement = {
    x402Version: 2,
    resource: resourceUrl,
    accepts: [
      {
        scheme: "exact",
        network: env.X402_NETWORK || DEFAULT_NETWORK,
        amount: env.X402_PRICE_ATOMIC || DEFAULT_PRICE_ATOMIC,
        asset: env.X402_ASSET || DEFAULT_USDC_SEPOLIA,
        payTo,
        maxTimeoutSeconds: 60,
        extra: {
          name: "open-climate-verify certificate",
          version: "1",
        },
      },
    ],
  };
  const encoded = btoa(JSON.stringify(requirement));
  return { requirement, encoded };
}

async function verifyX402Payment(env, paymentHeader, requirement) {
  if (env.X402_TEST_MODE === "true") {
    return {
      ok: paymentHeader === "test-valid-receipt",
      reason:
        paymentHeader === "test-valid-receipt"
          ? "test_mode_accepted"
          : "test_mode_invalid_receipt",
    };
  }
  const facilitator = (env.X402_FACILITATOR_URL || DEFAULT_FACILITATOR).replace(
    /\/$/,
    ""
  );
  let paymentPayload;
  try {
    paymentPayload = JSON.parse(atob(paymentHeader));
  } catch {
    return { ok: false, reason: "malformed_base64_payment_header" };
  }

  const resp = await fetch(`${facilitator}/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      x402Version: 2,
      paymentPayload,
      paymentRequirements: requirement.accepts[0],
    }),
  });
  if (!resp.ok) {
    return { ok: false, reason: `facilitator_http_${resp.status}` };
  }
  const data = await resp.json();
  return {
    ok: Boolean(data.isValid),
    reason: data.invalidReason || (data.isValid ? "verified" : "rejected"),
  };
}

async function emitStripeMeterEvent(env, customerId, identifier) {
  const apiKey = (env.STRIPE_SECRET_KEY || "").trim();
  const eventName = (env.STRIPE_METER_EVENT_NAME || "").trim();
  if (!apiKey || !eventName || !customerId) {
    return { sent: false, reason: "stripe_not_configured_or_missing_customer" };
  }
  const params = new URLSearchParams();
  params.set("event_name", eventName);
  params.set("identifier", identifier);
  params.set("payload[stripe_customer_id]", customerId);
  params.set("payload[value]", "1");

  const resp = await fetch("https://api.stripe.com/v1/billing/meter_events", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: params.toString(),
  });
  return { sent: resp.ok, status: resp.status };
}

export default {
  async fetch(request, env = {}, ctx = null) {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
          "Access-Control-Allow-Headers":
            "Content-Type, PAYMENT-SIGNATURE, X-PAYMENT, X-Stripe-Customer-Id",
        },
      });
    }

    const x402Enabled = env.X402_ENABLED === "true";
    const stripeEnabled = Boolean(
      (env.STRIPE_SECRET_KEY || "").trim() &&
        (env.STRIPE_METER_EVENT_NAME || "").trim()
    );
    const payToConfigured = Boolean((env.PAY_TO_ADDRESS || "").trim());

    if (request.method === "GET" && url.pathname === "/health") {
      return jsonResponse({
        status: "ok",
        service: "open-climate-verify-cert",
        billing_mode: x402Enabled
          ? "x402"
          : stripeEnabled
            ? "stripe_metered"
            : "free_open",
        x402_enabled: x402Enabled,
        stripe_enabled: stripeEnabled,
        pay_to_configured: payToConfigured,
      });
    }

    if (request.method === "POST" && url.pathname === "/v1/certificate") {
      let body;
      try {
        body = await request.json();
      } catch {
        return jsonResponse({ error: "Invalid JSON body" }, 400);
      }

      const validationError = validateVerificationPayload(body);
      if (validationError) {
        return jsonResponse({ error: validationError }, 400);
      }

      let billingStatus = { rail: "free_open", paid: false };

      if (x402Enabled) {
        if (!payToConfigured) {
          return jsonResponse(
            {
              error: "x402_misconfigured",
              message:
                "X402_ENABLED=true but PAY_TO_ADDRESS secret is not set by operator.",
            },
            503
          );
        }
        const { requirement, encoded } = buildPaymentRequired(env, url.href);
        const paymentHeader =
          request.headers.get("PAYMENT-SIGNATURE") ||
          request.headers.get("X-PAYMENT");

        if (!paymentHeader) {
          return jsonResponse(
            {
              error: "payment_required",
              message: "Supply a valid x402 v2 PAYMENT-SIGNATURE header.",
              paymentRequirements: requirement,
            },
            402,
            { "PAYMENT-REQUIRED": encoded }
          );
        }

        const verification = await verifyX402Payment(
          env,
          paymentHeader,
          requirement
        );
        if (!verification.ok) {
          return jsonResponse(
            {
              error: "payment_verification_failed",
              reason: verification.reason,
            },
            402,
            { "PAYMENT-REQUIRED": encoded }
          );
        }
        billingStatus = {
          rail: "x402",
          paid: true,
          network: requirement.accepts[0].network,
          amount_atomic: requirement.accepts[0].amount,
        };
      }

      const issuedAt = new Date().toISOString();
      const canonical = canonicalStringify({
        metric: body.metric,
        entity: body.entity,
        source_a: body.source_a,
        source_b: body.source_b,
        comparisons: body.comparisons,
        passed: body.passed,
      });
      const digest = await sha256Hex(canonical);
      const certificateId = `ocv-cert-${digest.slice(0, 16)}`;

      let signature = null;
      if ((env.CERT_SIGNING_SECRET || "").trim()) {
        signature = await hmacSha256Hex(
          env.CERT_SIGNING_SECRET.trim(),
          `${certificateId}:${issuedAt}:${digest}`
        );
      }

      if (stripeEnabled) {
        const customerId =
          request.headers.get("X-Stripe-Customer-Id") ||
          (env.STRIPE_DEFAULT_CUSTOMER_ID || "").trim();
        const meterPromise = emitStripeMeterEvent(
          env,
          customerId,
          `${certificateId}-${Date.now()}`
        );
        if (ctx && typeof ctx.waitUntil === "function" && env.STRIPE_SYNC !== "true") {
          ctx.waitUntil(meterPromise);
          billingStatus = {
            ...billingStatus,
            stripe_meter: customerId ? "queued" : "skipped_no_customer",
          };
        } else {
          const meterRes = await meterPromise;
          billingStatus = { ...billingStatus, stripe_meter: meterRes };
        }
      }

      return jsonResponse({
        certificate_id: certificateId,
        issued_at: issuedAt,
        digest_sha256: digest,
        signature_hmac_sha256: signature,
        verified_payload: {
          metric: body.metric,
          entity: body.entity,
          passed: body.passed,
          comparisons_count: body.comparisons.length,
        },
        billing: billingStatus,
      });
    }

    return jsonResponse(
      {
        error: "not_found",
        endpoints: ["GET /health", "POST /v1/certificate"],
      },
      404
    );
  },
};
