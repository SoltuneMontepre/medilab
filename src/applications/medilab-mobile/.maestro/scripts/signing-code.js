// The code a signing authenticator of SIGNING_SECRET shows now (RFC 6238: HMAC-SHA1, 6 digits, 30 seconds), into
// output.signingCode. Maestro's JavaScript has no crypto, so SHA-1 is written out here.

function base32Bytes(text) {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bytes = [];
  let bits = 0;
  let value = 0;
  for (const letter of text.replace(/=+$/, "").toUpperCase()) {
    value = (value << 5) | alphabet.indexOf(letter);
    bits += 5;
    if (bits >= 8) {
      bytes.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  return bytes;
}

function sha1(bytes) {
  const words = [];
  const length = bytes.length;
  const padded = bytes.concat([0x80]);
  while (padded.length % 64 !== 56) {
    padded.push(0);
  }
  const bitLength = length * 8;
  for (let shift = 56; shift >= 0; shift -= 8) {
    padded.push(shift >= 32 ? 0 : (bitLength >>> shift) & 0xff);
  }
  for (let index = 0; index < padded.length; index += 4) {
    words.push((padded[index] << 24) | (padded[index + 1] << 16) | (padded[index + 2] << 8) | padded[index + 3]);
  }
  let [h0, h1, h2, h3, h4] = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0];
  const rotate = (word, count) => (word << count) | (word >>> (32 - count));
  for (let block = 0; block < words.length; block += 16) {
    const w = words.slice(block, block + 16);
    for (let index = 16; index < 80; index += 1) {
      w[index] = rotate(w[index - 3] ^ w[index - 8] ^ w[index - 14] ^ w[index - 16], 1);
    }
    let [a, b, c, d, e] = [h0, h1, h2, h3, h4];
    for (let index = 0; index < 80; index += 1) {
      let f;
      let k;
      if (index < 20) {
        f = (b & c) | (~b & d);
        k = 0x5a827999;
      } else if (index < 40) {
        f = b ^ c ^ d;
        k = 0x6ed9eba1;
      } else if (index < 60) {
        f = (b & c) | (b & d) | (c & d);
        k = 0x8f1bbcdc;
      } else {
        f = b ^ c ^ d;
        k = 0xca62c1d6;
      }
      const next = (rotate(a, 5) + f + e + k + w[index]) | 0;
      [e, d, c, b, a] = [d, c, rotate(b, 30), a, next];
    }
    [h0, h1, h2, h3, h4] = [(h0 + a) | 0, (h1 + b) | 0, (h2 + c) | 0, (h3 + d) | 0, (h4 + e) | 0];
  }
  return [h0, h1, h2, h3, h4].flatMap((word) => [(word >>> 24) & 0xff, (word >>> 16) & 0xff, (word >>> 8) & 0xff, word & 0xff]);
}

function hmacSha1(key, message) {
  const block = key.length > 64 ? sha1(key) : key.slice();
  while (block.length < 64) {
    block.push(0);
  }
  const inner = sha1(block.map((byte) => byte ^ 0x36).concat(message));
  return sha1(block.map((byte) => byte ^ 0x5c).concat(inner));
}

function signingCode(secret, seconds) {
  const counter = Math.floor(seconds / 30);
  const message = [0, 0, 0, 0, (counter >>> 24) & 0xff, (counter >>> 16) & 0xff, (counter >>> 8) & 0xff, counter & 0xff];
  const mac = hmacSha1(base32Bytes(secret), message);
  const offset = mac[19] & 0xf;
  const code = (((mac[offset] & 0x7f) << 24) | (mac[offset + 1] << 16) | (mac[offset + 2] << 8) | mac[offset + 3]) % 1000000;
  return String(code).padStart(6, "0");
}

output.signingCode = signingCode(SIGNING_SECRET, Date.now() / 1000);
