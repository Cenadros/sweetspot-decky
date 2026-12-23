// Texts of the backend's in the interface's language (src/i18n/parts.ts). Usage: node --experimental-strip-types tests/frontend/i18n.test.ts
import assert from "node:assert/strict";
import { translated } from "../../src/i18n/parts.ts";

const map = { Alto: "High", Medio: "Medium", "FSR 3 / DLSS": "FSR 3 or DLSS" };
assert.equal(translated(map, "Alto"), "High");
assert.equal(translated(map, "Alto / Medio"), "High / Medium");
assert.equal(translated(map, "Alto / 67 %"), "High / 67 %", "what isn't in it stays");
assert.equal(translated(map, "FSR 3 / DLSS"), "FSR 3 or DLSS", "one text with a slash of its own");
assert.equal(translated({}, "Alto / Medio"), "Alto / Medio");
console.log("i18n: 5 checks passed");
