import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { viewport } from "../dist/index.js";

const cases = JSON.parse(readFileSync(new URL("../../../fixtures/openaxis-1.0/viewport-samples.json", import.meta.url), "utf8"));
function capture({ bounds }) {
  if (!bounds) return viewport.clear();
  const make = bounds.coordinate_space === "client-relative" ? viewport.clientRelative : viewport.desktopRelative;
  return make(bounds.rect, bounds.window);
}

test("viewport samples retain geometry and identity across captures", () => {
  const seen = [];
  for (const fact of cases.valid) {
    const input = structuredClone(fact);
    const sample = capture(input);
    if (input.bounds) {
      input.bounds.rect.width = 0;
      sample.fact().bounds.rect.width = 0;
      assert.ok(Object.isFrozen(sample.rect));
    }
    assert.deepEqual(sample.fact(), fact);
    assert.ok(sample.equals(capture(fact)));
    assert.ok(seen.every(previous => !sample.equals(previous)));
    seen.push(sample);
  }
  for (const fact of cases.invalid) assert.throws(() => capture(fact));
  for (const width of [true, "1", Infinity, NaN])
    assert.throws(() => viewport.clientRelative({x: 0, y: 0, width, height: 1}));
});
