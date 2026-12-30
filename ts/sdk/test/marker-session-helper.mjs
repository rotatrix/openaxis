import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { encode } from "@msgpack/msgpack";
import { DEFAULT_MARKER_STYLES } from "@openaxis/sdk";

const fixture = JSON.parse(readFileSync(new URL("../../../fixtures/openaxis-1.0/markers.json", import.meta.url)));
const flush = async scheduler => {
  scheduler?.run();
  await new Promise(resolve => setImmediate(resolve));
};
const pivot = (target, anchor, point = [1,2,3]) => ({ type: target + ".pivot", gesture_id: 7, point, anchor });

export async function markerLifecycle(t, setup) {
  const { client, session, camera, object, scheduler, socket } = await setup(t);
  const events = [];
  for (const [target,adapter] of [["camera",camera],["object",object]]) {
    adapter.showNavigationMarkers = (context, actual, markers) => {
      assert.equal(actual, target);
      events.push({ target, context, markers });
    };
  }
  const deliver = async message => { socket.receive(message); await flush(scheduler) };
  for (const {message,roles} of fixture.pivot_snapshots) {
    await deliver(message);
    assert.deepEqual(events.at(-1).markers.map(m => m.role), roles);
    assert.equal(events.at(-1).target, message.type.split(".")[0]);
  }
  await deliver(pivot("camera",[6,7,8]));
  const contexts = [camera.context,object.context];
  events.length = 0;
  await deliver(fixture.styles);
  assert.deepEqual(events.map(e => e.target), ["camera","object"]);
  assert.deepEqual(events.map(e => e.context), contexts);
  assert.deepEqual(events.map(e => e.markers[1].point), [[6,7,8],[1,4,3]]);
  assert.ok(events.every(e => e.markers[0].style.outerRadiusPx === 2));
  await deliver({ type: "navigation.marker_styles", roles: [] });
  assert.equal(events.length, 2);
  await deliver(fixture.styles);
  assert.equal(events.length, 2);
  client.sendCapabilities([]);
  await flush(scheduler);
  assert.ok(events.slice(-2).every(e => e.markers[0].style === DEFAULT_MARKER_STYLES.pivot));
  camera.context = {}; session.checkContext(); await flush(scheduler);
  assert.deepEqual(events.slice(-2).map(e => [e.context,e.markers]), contexts.map(c => [c,[]]));
  assert.deepEqual(camera.pivots, []); assert.deepEqual(object.pivots, []);
}

export async function markerReentrancy(t, setup) {
  const { client, camera, object, scheduler, socket } = await setup(t);
  const objectEvents = [];
  camera.showNavigationMarkers = (_c,_target,markers) => {
    if (markers[0]?.style.outerRadiusPx === 2) socket.receive({type:"motion_start",gesture_id:8});
  };
  object.showNavigationMarkers = (_c,_target,markers) => objectEvents.push(markers);
  socket.receive(pivot("camera",[4,5,6])); socket.receive(pivot("object",[5,6,7]));
  await flush(scheduler);
  socket.receive(fixture.styles); await flush(scheduler);
  assert.deepEqual(objectEvents.map(m => m.length), [2,0]);
  assert.equal(objectEvents[0][0].style, DEFAULT_MARKER_STYLES.pivot);
  const staleReceive = socket.onmessage, staleClose = socket.onclose;
  await client.disconnect();
  assert.equal(client.markerStyles, undefined);
  const connected = client.connect();
  const replacement = socket.constructor.latest;
  replacement.readyState = 1; replacement.onopen();
  replacement.receive({type:"hello_ack",proto:"openaxis/1.0",server_name:"replacement"});
  await connected;
  staleReceive({ data: encode(fixture.styles) }); staleClose();
  assert.equal(client.markerStyles, undefined);
  replacement.receive({type:"motion_start",gesture_id:9});
  replacement.receive({type:"request",id:4,method:"navigation.query",params:{gesture_id:9,values:["object.pose"]}});
  await flush(scheduler);
  replacement.receive({...pivot("object",[5,6,7]),gesture_id:9}); await flush(scheduler);
  assert.equal(objectEvents.at(-1)[0].style, DEFAULT_MARKER_STYLES.pivot);
}

export async function markerFallback(t, setup) {
  const { camera, object, scheduler, socket } = await setup(t);
  const legacy = [];
  camera.showCameraFeedback = (_c, feedback) => legacy.push(feedback);
  for (const target of ["camera","object"]) {
    for (const anchor of [[3,4,5],[5,6,7]]) {
      socket.receive(pivot(target,anchor)); await flush(scheduler);
    }
  }
  socket.receive(fixture.styles); await flush(scheduler);
  assert.deepEqual(object.pivots, [[1,2,3]]);
  assert.deepEqual(legacy.map(f => f.anchor), [[3,4,5],[5,6,7]]);
  socket.receive({type:"motion_end",gesture_id:7}); await flush(scheduler);
  assert.deepEqual(object.pivots, [[1,2,3],undefined]); assert.equal(legacy.at(-1), undefined);
}
