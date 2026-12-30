import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { configureLogging } from "../dist/index.js";
import { proof, trust } from "./authorization-helper.mjs";
import { decode, encode } from "@msgpack/msgpack";
import { ConnectionState, OpenAxisClient, PROTO_VERSION } from "../dist/index.js";

const bytes = value => {
  const encoded = encode(value);
  return encoded.buffer.slice(encoded.byteOffset, encoded.byteOffset + encoded.byteLength);
};

class FakeWebSocket {
  static instances = [];
  readyState = 0;
  binaryType = "";
  sent = [];
  onopen = null;
  onmessage = null;
  onerror = null;
  onclose = null;

  constructor(url) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }
  open() { this.readyState = 1; this.onopen?.({}) }
  message(value) { this.onmessage?.({ data: bytes(value) }) }
  send(value) { const m=decode(value); this.sent.push(m); if(m.type==="request"&&m.method==="q")queueMicrotask(()=>this.message({type:"response",id:m.id,result:proof(m.params.c)})); }
  close() { this.readyState = 3; this.onclose?.({}) }
}

globalThis.WebSocket = FakeWebSocket;

test("verification failure prevents Connected", async () => {
  const states=[];
  const client=new OpenAxisClient({clientName:"untrusted"},{onStateChange:s=>states.push(s)});
  const connecting=client.connect();const socket=FakeWebSocket.instances.at(-1);
  socket.open();socket.message({type:"hello_ack",proto:PROTO_VERSION,server_name:"test"});
  await assert.rejects(connecting,/invalid_proof/);
  assert.equal(client.state,ConnectionState.Disconnected);
  assert.ok(!states.includes(ConnectionState.Connected));
});

test("browser connects without q or identity", async () => {
  const original=globalThis.process, oldSelf=globalThis.self;
  const client=new OpenAxisClient({clientName:"browser"});
  try {
    globalThis.process=undefined;globalThis.self={};
    const connecting=client.connect();const socket=FakeWebSocket.instances.at(-1);
    socket.open();socket.message({type:"hello_ack",proto:PROTO_VERSION,server_name:"test"});
    await connecting;
    assert.equal(client.verificationStatus,"not_checked_browser");
    assert.equal(socket.sent.filter(m=>m.type==="request").length,0);
    await client.disconnect();
  } finally {globalThis.process=original;globalThis.self=oldSelf;await client.disconnect();}
});

async function connect(listener = {}) {
  const client = trust(new OpenAxisClient({ clientName: "test" }, listener));
  const connecting = client.connect();
  const socket = FakeWebSocket.instances.at(-1);
  socket.open();
  const version = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")).version;
  assert.deepEqual(socket.sent[0], { type: "hello", proto: PROTO_VERSION, client_name: "test", sdk: { name: "openaxis-typescript", version } });
  assert.equal(client.state, ConnectionState.Connecting);
  socket.message({ type: "hello_ack", proto: PROTO_VERSION, server_name: "test-server" });
  await connecting;
  assert.equal(client.state, ConnectionState.Connected);
  return { client, socket };
}

test("marker styles follow successfully advertised capabilities on the current connection", async t => {
  const seen = [];
  const { client, socket } = await connect({ onNavigationMarkerStyles: snapshot => seen.push(snapshot) });
  t.after(() => client.disconnect());
  const snapshot = { type: "navigation.marker_styles", roles: { pivot: {
    color: [7,8,9], inner_radius_px: 0, outer_radius_px: 2, outline_color: [0,0,0], outline_width_px: 1,
  } } };
  socket.message(snapshot);
  assert.equal(client.markerStyles, undefined);
  // The connection manager publishes metadata through the captured sender.
  const send = client.captureNavigationSender();
  send({ type: "capabilities", capabilities: ["navigation"] });
  socket.message(snapshot);
  assert.deepEqual(client.markerStyles, snapshot);
  send({ type: "capabilities", capabilities: [] });
  socket.message(snapshot);
  client.sendCapabilities([]);
  assert.deepEqual(seen, [snapshot, { type: "navigation.marker_styles", roles: {} }]);
  assert.deepEqual(client.markerStyles.roles, {});
  client.sendCapabilities(["navigation"]);
  socket.message(snapshot);
  assert.deepEqual(client.markerStyles, snapshot);
  client.sendCapabilities([]);
  socket.message(snapshot);
  assert.deepEqual(client.markerStyles.roles, {});
});

test("withdrawal inside a marker listener supersedes the in-flight notification", async t => {
  const { client, socket } = await connect();
  t.after(() => client.disconnect());
  client.addListener({ onNavigationMarkerStyles: ({ roles }) => {
    if (Object.keys(roles).length) client.sendCapabilities([]);
  } });
  const seen = [];
  client.addListener({ onNavigationMarkerStyles: ({ roles }) => seen.push(roles) });
  client.sendCapabilities(["navigation"]);
  socket.message({ type: "navigation.marker_styles", roles: { future: {} } });
  assert.deepEqual(seen, [{}]);
});

test("connect waits for a validated hello_ack", async () => {
  const states = [];
  const { client } = await connect({ onStateChange: state => states.push(state) });
  assert.deepEqual(states, [ConnectionState.Connecting, ConnectionState.Connected]);
  await client.disconnect();
  assert.equal(client.state, ConnectionState.Disconnected);
});

test("request IDs stop at the shared maximum instead of wrapping", async () => {
  const { client, socket } = await connect();
  client.nextRequestId = Number.MAX_SAFE_INTEGER;
  const pending = client.request("example", {});
  const request = socket.sent.at(-1);
  assert.equal(request.id, Number.MAX_SAFE_INTEGER);
  socket.message({ type: "response", id: request.id, result: {} });
  await pending;
  assert.throws(() => client.request("example", {}), /exhausted/);
  await client.disconnect();
});

test("disconnect after hello_ack cannot resurrect the retired socket", async () => {
  const client = new OpenAxisClient({ clientName: "retired-handshake" });
  const connecting = client.connect();
  const socket = FakeWebSocket.instances.at(-1);
  socket.open();
  socket.message({ type: "hello_ack", proto: PROTO_VERSION, server_name: "test-server" });
  await client.disconnect();
  await assert.rejects(connecting, /closed during handshake/);
  assert.equal(client.state, ConnectionState.Disconnected);
  assert.equal(socket.readyState, 3);
});

test("client declares an optional target in hello", async () => {
  const metadata = JSON.parse(readFileSync(new URL("../../../fixtures/openaxis-1.0/logging.json", import.meta.url))).client_metadata;
  const records = [];
  const log = configureLogging("metadata", { sinks: [(_, message) => records.push(message)] });
  assert.ok(!records[0].includes("unknown"));
  const client = trust(new OpenAxisClient({ clientName: metadata.client_name, clientVersion: metadata.client_version, target: metadata.target }));
  const connecting = client.connect();
  const declared = JSON.parse(records.at(-1).split("OpenAxis client metadata: ")[1]);
  const socket = FakeWebSocket.instances.at(-1);
  socket.open();
  assert.deepEqual(socket.sent[0], declared);
  assert.deepEqual(socket.sent[0].target, metadata.target);
  assert.equal(socket.sent[0].client_version, "2.3.4");
  socket.message({ type: "hello_ack", proto: PROTO_VERSION, server_name: "test-server" });
  await connecting;
  await client.disconnect();
  log.close();
  assert.throws(() => new OpenAxisClient({ clientName: "bad", target: { pid: 0 } }), /positive/);
  assert.throws(() => new OpenAxisClient({ clientName: "bad", target: {} }), /requires pid or app/);
});

test("failed attempts log their own metadata without invented versions", async () => {
  const records = [];
  const log = configureLogging("failed-metadata", { sinks: [(_, message) => records.push(message)] });
  for (const clientName of ["first", "second", "first"]) {
    const client = new OpenAxisClient({ clientName });
    const connecting = client.connect();
    const declared = JSON.parse(records.at(-1).split("OpenAxis client metadata: ")[1]);
    assert.equal(declared.client_name, clientName);
    assert.ok(!("client_version" in declared));
    assert.ok(!("target" in declared));
    FakeWebSocket.instances.at(-1).onerror();
    await assert.rejects(connecting, /WebSocket error/);
  }
  log.close();
});

test("disconnect cancels an in-progress handshake", async () => {
  const client = new OpenAxisClient({ clientName: "test", handshakeTimeoutMs: 1_000 });
  const connecting = client.connect();
  const socket = FakeWebSocket.instances.at(-1);
  socket.open();
  await client.disconnect();
  await assert.rejects(connecting, /connection closed/);
  assert.equal(client.state, ConnectionState.Disconnected);
});

test("correlated requests resolve and reject", async () => {
  const { client, socket } = await connect();
  const success = client.request("example.success", { value: 1 });
  const request = socket.sent.at(-1);
  socket.message({ type: "response", id: request.id, result: { ok: true } });
  assert.deepEqual(await success, { ok: true });

  const failure = client.request("example.failure");
  const failedRequest = socket.sent.at(-1);
  socket.message({ type: "response", id: failedRequest.id, error: { code: "unavailable", message: "not now" } });
  await assert.rejects(failure, error => error.code === "unavailable");
  await client.disconnect();
});

test("command requests protect their method-owned name", async () => {
  const { client, socket } = await connect();
  const command = client.executeCommand("view.fit", { animated: false });
  const request = socket.sent.at(-1);
  assert.deepEqual(request, {
    type: "request", id: request.id, method: "command.execute",
    params: { name: "view.fit", animated: false },
  });
  socket.message({ type: "response", id: request.id, result: {} });
  await command;
  await assert.rejects(client.executeCommand("view.fit", { name: "different" }), /reserved 'name'/);
  await client.disconnect();
});

test("disconnect rejects pending requests", async () => {
  const { client } = await connect();
  const pending = client.request("example.pending", {}, { timeoutMs: null });
  await client.disconnect();
  await assert.rejects(pending, /connection closed/);
});

test("navigation.query is typed and unknown requests receive unsupported", async () => {
  const { client, socket } = await connect({
    onNavigationQuery(query) {
      query.complete(query.evaluate(name => name === "document.id" ? "doc" : undefined));
      return true;
    },
  });
  socket.message({ type: "request", id: 7, method: "navigation.query", params: { values: ["document.id"] } });
  assert.deepEqual(socket.sent.at(-1), { type: "response", id: 7, result: { values: { "document.id": "doc" } } });
  socket.message({ type: "request", id: 8, method: "future.method", params: {} });
  assert.equal(socket.sent.at(-1).error.code, "unsupported");
  await client.disconnect();
});

test("unknown messages are delivered as extensions", async () => {
  const extensions = [];
  const { client, socket } = await connect({ onExtension: (type, message) => extensions.push([type, message]) });
  socket.message({ type: "com.example.message", value: 1 });
  assert.deepEqual(extensions, [["com.example.message", { type: "com.example.message", value: 1 }]]);
  await client.disconnect();
});
