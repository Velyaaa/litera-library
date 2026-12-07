import test from "node:test";
import assert from "node:assert/strict";
import { createProgressSaver } from "./reading-sync.js";

test("rapid navigation saves the latest pending page", async () => {
  const sent = [];
  const saver = createProgressSaver(
    async (value) => sent.push(value),
    () => {},
  );
  saver.enqueue({ page: 1 });
  saver.enqueue({ page: 2 });
  saver.enqueue({ page: 3 });
  await saver.flush();
  assert.deepEqual(sent, [{ page: 3 }]);
  await saver.close();
});
test("an in-flight older save finishes before the newer page is sent", async () => {
  const sent = [];
  let release;
  const saver = createProgressSaver(
    (value) => {
      sent.push(value.page);
      return value.page === 1
        ? new Promise((resolve) => (release = resolve))
        : Promise.resolve();
    },
    () => {},
  );
  saver.enqueue({ page: 1 });
  const first = saver.flush();
  saver.enqueue({ page: 2 });
  saver.enqueue({ page: 3 });
  assert.deepEqual(sent, [1]);
  release();
  await first;
  assert.deepEqual(sent, [1, 3]);
  await saver.close();
});
test("failure retains progress for explicit retry without a retry loop", async () => {
  let attempts = 0;
  const statuses = [];
  const saver = createProgressSaver(
    async () => {
      attempts++;
      if (attempts === 1) throw new Error("offline");
    },
    (status) => statuses.push(status),
  );
  saver.enqueue({ page: 5 });
  assert.equal(await saver.flush(), false);
  assert.equal(attempts, 1);
  assert.equal(statuses.at(-1), "error");
  await new Promise((resolve) => setTimeout(resolve, 1100));
  assert.equal(attempts, 1);
  await saver.retry();
  assert.equal(attempts, 2);
  assert.equal(statuses.at(-1), "saved");
  await saver.close();
});
test("replacement conflict stops automatic writes", async () => {
  let attempts = 0;
  const statuses = [];
  const saver = createProgressSaver(
    async () => {
      attempts++;
      const error = new Error("changed");
      error.status = 409;
      throw error;
    },
    (status) => statuses.push(status),
  );
  saver.enqueue({ page: 1 });
  await saver.flush();
  saver.enqueue({ page: 2 });
  await saver.flush();
  assert.equal(attempts, 1);
  assert.equal(statuses.at(-1), "changed");
  await saver.close();
});
test("leaving flushes pending progress with keepalive and no detached UI updates", async () => {
  const sent = [],
    statuses = [];
  const saver = createProgressSaver(
    async (value, keepalive) => sent.push({ value, keepalive }),
    (s) => statuses.push(s),
  );
  saver.enqueue({ page: 7 });
  const before = statuses.length;
  await saver.close();
  assert.equal(sent[0].keepalive, true);
  assert.equal(sent[0].value.page, 7);
  assert.equal(statuses.length, before);
});
