const { createHmac } = require("node:crypto");

const BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const TIMESTEP = 30;

function base32Bytes(secret) {
  let bits = "";
  for (const letter of secret.replace(/=/g, "").toUpperCase()) {
    const value = BASE32.indexOf(letter);
    if (value < 0) throw new Error("The demo signing secret is not base32.");
    bits += value.toString(2).padStart(5, "0");
  }
  const bytes = [];
  for (let start = 0; start + 8 <= bits.length; start += 8) bytes.push(Number.parseInt(bits.slice(start, start + 8), 2));
  return Buffer.from(bytes);
}

// The 6-digit authenticator code of a base32 secret at a moment in milliseconds, as RFC 6238 computes it.
function totp(secret, moment = Date.now()) {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(moment / 1000 / TIMESTEP)));
  const digest = createHmac("sha1", base32Bytes(secret)).update(counter).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

// Every demo person signs with the same authenticator secret, which a deployed demo replaces through the environment.
const DEMO_SECRET = process.env.MEDILAB_DEMO_SIGNING_SECRET || "MEDILABDEMOSIGNINGKEY234567ABCDE";

function signingTasks(secret = DEMO_SECRET) {
  return {
    signingCode() {
      return totp(secret);
    },
  };
}

module.exports = { DEMO_SECRET, signingTasks, totp };
