import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { estimate, poll, submit } from "../cookbook.ts";

async function fixture(name: string) {
  return JSON.parse(await readFile(new URL("../examples/" + name + ".json", import.meta.url), "utf8"));
}
test("same snapshots price text, first frame and reference video", async () => {
  assert.equal(estimate(await fixture("text")).estimated_credits, 60);
  assert.equal(estimate(await fixture("image")).estimated_credits, 60);
  const ref = await fixture("reference-video");
  assert.equal(estimate(ref, 5).estimated_credits, 70);
  const fast = await fixture("fast");
  assert.equal(estimate(fast).estimated_credits, 30);
  assert.throws(() => estimate({ ...fast, duration_seconds: 16 }));
  assert.throws(() => estimate({ ...fast, resolution: "1080p" }));
  assert.throws(() => estimate(ref));
});
test("submit once and resume by ID without posting again", async () => {
  const dir = await mkdtemp(join(tmpdir(), "cookbook-"));
  const receipt = join(dir, "job.receipt");
  const calls: string[] = [];
  const states = ["queued", "running", "completed"];
  async function request(method: string, path: string) {
    calls.push(method + " " + path);
    return { job: { id: "job-42", status: states.shift() } };
  }
  try {
    const input = await fixture("text");
    await submit(input, receipt, request);
    assert.equal((await readFile(receipt, "utf8")).trim().split("\n").at(-1), "job-42");
    await assert.rejects(submit(input, receipt, request), /EEXIST/);
    assert.equal((await poll("job-42", true, 1000, 0, request)).status, "completed");
    assert.deepEqual(calls, ["POST /v1/videos", "GET /v1/videos/job-42", "GET /v1/videos/job-42"]);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
test("loss leaves a receipt and placeholders block submission", async () => {
  const dir = await mkdtemp(join(tmpdir(), "cookbook-"));
  const path = join(dir, "attempt.receipt");
  let posts = 0;
  const lose = async () => { posts++; throw new Error("lost"); };
  try {
    await assert.rejects(submit(await fixture("image"), path, lose), /placeholder/);
    const text = await fixture("text");
    await assert.rejects(submit(text, path, lose), /Keep the receipt/);
    await assert.rejects(submit(text, path, lose), /EEXIST/);
    assert.equal(posts, 1);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
test("terminal status and bounded polling", async () => {
  const job = (status: string) => async () => ({ job: { id: "a", status } });
  for (const status of ["failed", "expired", "cancelled"])
    assert.equal((await poll("a", true, 1000, 0, job(status))).status, status);
  await assert.rejects(poll("a", true, 0, 0, job("running")), /timed out/);
  await assert.rejects(poll("b", false, 0, 0, job("completed")), /does not match/);
});
