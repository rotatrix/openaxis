import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { AsyncNavigationSession, ConnectionState, NavigationQuery, NavigationSession, UNAVAILABLE } from "../dist/index.js";

const fixture = JSON.parse(readFileSync(new URL("../../../fixtures/openaxis-1.0/viewport-lifecycle.json", import.meta.url)));
const turn = () => new Promise(resolve => setImmediate(resolve));
const pose = { t: [0,0,3], r: [0,0,0], fov: 1 };

for (const Session of [NavigationSession, AsyncNavigationSession]) for (const declared of [false, true]) {
  test(`${Session.name} viewport lifecycle with ${declared ? "declared" : "discovered"} support`, async t => {
    let context;
    const reports = [];
    const client = {
      state: ConnectionState.Connected,
      attachNavigation: () => () => {},
      captureNavigationSender: () => message => { if (message.type === "viewport.bounds") reports.push(message) },
    };
    const adapter = {
      captureContext: () => context,
      isCurrent: captured => captured === context,
      beginQuery: () => ({ resolve: name => name === "camera.pose" ? pose :
        name === "viewport.bounds" ? { bounds: fixture.bounds } : UNAVAILABLE }),
      applyPose() { throw Error("lost context must never receive a pose") },
    };
    const session = new Session(client, adapter, { reportsViewportBounds: declared });
    t.after(() => session.close());
    const stages = [];
    async function capture() {
      await turn();
      stages.push(reports.splice(0).map(message => {
        if (message.bounds === null) { assert.equal(message.gesture_id, undefined); return "clear" }
        assert.deepEqual(message.bounds, fixture.bounds);
        if (message.gesture_id === undefined) return "idle";
        assert.equal(message.gesture_id, 7);
        return "bound";
      }));
    }
    await capture();
    context = {};
    session.viewportChanged();
    await capture();
    session.onMotionStart(7);
    session.onNavigationQuery(new NavigationQuery({ type: "request", id: 1, method: "navigation.query",
      params: { gesture_id: 7, values: ["camera.pose"] } }, () => {}, assert.fail));
    await turn();
    session.viewportChanged();
    await capture();
    context = undefined;
    session.checkContext();
    await capture();
    session.onStateChange(ConnectionState.Disconnected);
    session.onStateChange(ConnectionState.Connected);
    await capture();
    assert.deepEqual(stages, fixture.reports[declared ? "declared" : "auto"]);
  });
}
