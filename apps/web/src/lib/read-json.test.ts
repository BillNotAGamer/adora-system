import assert from "node:assert/strict";
import { test } from "node:test";

import { readJson } from "./read-json.ts";

const reply = (body: unknown, status = 200) => Promise.resolve(Response.json(body, { status }));
const silence = () => new Promise<Response>(() => undefined);

function scripted(...answers: Array<() => Promise<Response>>) {
  const calls = { count: 0 };
  const fetcher = (() => answers[calls.count++]!()) as typeof fetch;
  return { calls, fetcher };
}

test("asks again when the first read never comes back", async () => {
  const { calls, fetcher } = scripted(silence, () => reply({ name: "Huế" }));
  const result = await readJson("/x", { fetcher, askAgainAfterMs: [5], giveUpAfterMs: 500 });
  assert.deepEqual(result, { status: 200, data: { name: "Huế" } });
  assert.equal(calls.count, 2);
});

test("a quick answer is read once and a 404 is an answer", async () => {
  const ok = scripted(() => reply([1]));
  assert.deepEqual((await readJson("/x", { fetcher: ok.fetcher })).data, [1]);
  const missing = scripted(() => reply({}, 404));
  assert.deepEqual(await readJson("/x", { fetcher: missing.fetcher }), { status: 404, data: null });
  assert.equal(ok.calls.count + missing.calls.count, 2);
});

test("a server error is reported at once, and endless silence ends", async () => {
  const broken = scripted(() => reply({}, 503));
  await assert.rejects(readJson("/x", { fetcher: broken.fetcher }), /503/);
  assert.equal(broken.calls.count, 1);
  const { fetcher } = scripted(silence, silence);
  await assert.rejects(
    readJson("/x", { fetcher, askAgainAfterMs: [5], giveUpAfterMs: 20 }),
    /No answer/,
  );
});
