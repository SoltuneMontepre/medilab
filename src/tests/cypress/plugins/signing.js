const { createHmac } = require("node:crypto");

const BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const TIMESTEP = 30;
const lastCounters = new Map();

function base32Bytes(secret) {
  let bits = "";
  for (const letter of secret.replaceAll("=", "").toUpperCase()) {
    const value = BASE32.indexOf(letter);
    if (value < 0) throw new Error("The demo signing secret is not base32.");
    bits += value.toString(2).padStart(5, "0");
  }
  const bytes = [];
  for (let start = 0; start + 8 <= bits.length; start += 8) bytes.push(Number.parseInt(bits.slice(start, start + 8), 2));
  return Buffer.from(bytes);
}

function totpAtCounter(secret, counterValue) {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(counterValue));
  const digest = createHmac("sha1", base32Bytes(secret)).update(counter).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

// The 6-digit authenticator code of a base32 secret at a moment in milliseconds, as RFC 6238 computes it.
function totp(secret, moment = Date.now()) {
  return totpAtCounter(secret, Math.floor(moment / 1000 / TIMESTEP));
}

// A fresh code of the secret whose 30-second step has not been used yet in this run.
async function nextSigningCode(secret, scope = "") {
  const bucket = `${secret}:${scope}`;
  const nowCounter = Math.floor(Date.now() / 1000 / TIMESTEP);
  const previous = lastCounters.get(bucket) ?? 0;
  if (nowCounter > previous) {
    lastCounters.set(bucket, nowCounter);
    return totpAtCounter(secret, nowCounter);
  }
  if (previous === nowCounter) {
    lastCounters.set(bucket, nowCounter + 1);
    return totpAtCounter(secret, nowCounter + 1);
  }
  const waitMs = Math.max(50, previous * TIMESTEP * 1000 - Date.now() + 100);
  await new Promise((resolve) => setTimeout(resolve, waitMs));
  return nextSigningCode(secret, scope);
}

// After Odoo refuses a code as already used, the next code comes from a time step after the current one.
function skipSigningStep(secret, scope = "") {
  const nowCounter = Math.floor(Date.now() / 1000 / TIMESTEP);
  const bucket = `${secret}:${scope}`;
  lastCounters.set(bucket, Math.max(lastCounters.get(bucket) ?? 0, nowCounter + 1));
}

function wrongSigningCode(secret) {
  const nowCounter = Math.floor(Date.now() / 1000 / TIMESTEP);
  const accepted = new Set([nowCounter - 1, nowCounter, nowCounter + 1].map((step) => totpAtCounter(secret, step)));
  return ["000000", "111111", "222222", "333333"].find((code) => !accepted.has(code));
}

// Every demo person signs with the same authenticator secret, which a deployed demo replaces through the environment.
const DEMO_SECRET = process.env.MEDILAB_DEMO_SIGNING_SECRET || "MEDILABDEMOSIGNINGKEY234567ABCDE";

function signingTasks(secret = DEMO_SECRET) {
  return {
    signingCode(options) {
      if (typeof options === "string") {
        return nextSigningCode(options, "custom");
      }
      return nextSigningCode(options?.secret || secret, options?.login || "");
    },
    wrongSigningCode(customSecret) {
      return wrongSigningCode(customSecret || secret);
    },
    demoSigningSecret() {
      return secret;
    },
  };
}

module.exports = { DEMO_SECRET, nextSigningCode, signingTasks, skipSigningStep, totp, wrongSigningCode };
