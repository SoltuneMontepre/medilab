const assert = require("node:assert/strict");
const test = require("node:test");
const { signingTasks, totp } = require("./signing");

// The SHA-1 vectors of RFC 6238, whose secret is "12345678901234567890" in base32.
const RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ";

test("codes match the RFC 6238 vectors", () => {
  assert.equal(totp(RFC_SECRET, 59_000), "287082");
  assert.equal(totp(RFC_SECRET, 1_111_111_109_000), "081804");
  assert.equal(totp(RFC_SECRET, 1_234_567_890_000), "005924");
  assert.equal(totp(RFC_SECRET, 20_000_000_000_000), "353130");
});

test("the task gives the current code of the secret", () => {
  const code = signingTasks(RFC_SECRET).signingCode();
  assert.match(code, /^\d{6}$/);
  assert.ok([totp(RFC_SECRET), totp(RFC_SECRET, Date.now() - 30_000)].includes(code));
});

test("a secret outside base32 is refused", () => {
  assert.throws(() => totp("not base32!"), /not base32/);
});
