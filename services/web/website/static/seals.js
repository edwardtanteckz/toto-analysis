/* Recomputes the pick seals in the reader's browser: the same checks as scripts/verify_picks.py, on the text built into the page.
 * SHA-256 is written out here because the browser's own version is missing on pages opened from a file in some browsers. */
const SEALS = (() => {
  "use strict";
  const primes = (n) => { const out = []; for (let v = 2; out.length < n; v++) if (out.every((p) => v % p)) out.push(v); return out; };
  const frac = (x) => ((x - Math.floor(x)) * 4294967296) | 0;
  const K = primes(64).map((p) => frac(Math.cbrt(p))), H0 = primes(8).map((p) => frac(Math.sqrt(p)));

  function sha256(text) {
    const b = new TextEncoder().encode(text), n = b.length, size = ((n + 8) >> 6) + 1 << 6;
    const m = new Uint8Array(size), view = new DataView(m.buffer), h = H0.slice(), w = new Int32Array(64);
    m.set(b); m[n] = 0x80;
    view.setUint32(size - 8, Math.floor(n / 536870912)); view.setUint32(size - 4, n << 3);
    const rot = (x, k) => (x >>> k) | (x << (32 - k));
    for (let at = 0; at < size; at += 64) {
      for (let i = 0; i < 16; i++) w[i] = view.getInt32(at + i * 4);
      for (let i = 16; i < 64; i++) {
        const a = w[i - 15], c = w[i - 2];
        w[i] = w[i - 16] + (rot(a, 7) ^ rot(a, 18) ^ (a >>> 3)) + w[i - 7] + (rot(c, 17) ^ rot(c, 19) ^ (c >>> 10));
      }
      let [a, b2, c, d, e, f, g, x] = h;
      for (let i = 0; i < 64; i++) {
        const t1 = (x + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
        const t2 = ((rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + ((a & b2) ^ (a & c) ^ (b2 & c))) | 0;
        x = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b2; b2 = a; a = (t1 + t2) | 0;
      }
      [a, b2, c, d, e, f, g, x].forEach((v, i) => { h[i] = (h[i] + v) | 0; });
    }
    return h.map((v) => (v >>> 0).toString(16).padStart(8, "0")).join("");
  }

  const NAME = { toto: "TOTO", fourd: "4D" };
  // "method | numbers", as in the sealed text (the set number in front may skip one when a method was dropped)
  const line = (game, s) => `${s.lens} | ${game === "toto" ? s.numbers.map((n) => String(n).padStart(2, "0")).join(" ") : s.numbers}`;

  /* What is wrong with a seal, or null when it matches. shown: the picks this page shows for the draw. */
  function check(seal, shown) {
    if (sha256(seal.text) !== seal.sha256) return "the sealed text does not match its SHA-256";
    const [head, picks] = seal.text.split("\npicks:\n");
    const f = Object.fromEntries(head.split("\n").slice(1).map((l) => [l.slice(0, l.indexOf(": ")), l.slice(l.indexOf(": ") + 2)]));
    if (f.game !== NAME[seal.game] || f["draw date"] !== seal.draw_date || f["sealed at"] !== seal.sealed_at || (f.replaces || null) !== seal.replaces)
      return "the record differs from the sealed text";
    if ((Date.parse(seal.sealed_at) >= Date.parse(seal.draw_date + "T18:00:00+08:00")) !== seal.late) return "the late mark is wrong";
    if (shown && picks.trimEnd().split("\n").map((l) => l.slice(l.indexOf(" | ") + 3)).join("\n") !== shown.map((s) => line(seal.game, s)).join("\n"))
      return "the picks on this page are not the sealed ones";
    return null;
  }
  return { sha256, check };
})();
if (typeof module !== "undefined") module.exports = SEALS;
