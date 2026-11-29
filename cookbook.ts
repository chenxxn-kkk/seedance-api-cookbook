import { open, readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

type Settings = Record<string, unknown>;
type RequestFn = (method: string, path: string, body?: Settings) => Promise<unknown>;
type Job = { id: string; status: string; credits_reserved?: string | null; error_message?: string | null };
type Rates = { checked: string; settlement_usd_per_credit: number;
  models: Record<string, {max_seconds: number; output: Record<string, number>; video_input: Record<string, number>}> };
const rates: Rates = JSON.parse(await readFile(new URL("rates.json", import.meta.url), "utf8"));
const terminal = new Set(["completed", "failed", "cancelled", "expired"]);

async function api(method: string, path: string, body?: Settings): Promise<unknown> {
  const key = process.env.CALLIRRA_API_KEY;
  if (!key) throw new Error("Set CALLIRRA_API_KEY for network commands.");
  const response = await fetch("https://api.callirra.com" + path, {
    method, headers: { Authorization: "Bearer " + key, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined, redirect: "error", signal: AbortSignal.timeout(30_000),
  });
  if (!response.ok) throw new Error("Callirra returned HTTP " + response.status);
  return response.json();
}

function checkRequest(body: Settings, live = false): void {
  if (!body || !Object.hasOwn(rates.models, String(body.model))) throw new Error("Use a Seedance 2.x ID from rates.json.");
  const spec = rates.models[String(body.model)];
  if (!Object.hasOwn(spec.output, String(body.resolution))) throw new Error("Resolution outside the published rate snapshot.");
  const seconds = body.duration_seconds;
  if (typeof seconds !== "number" || !Number.isInteger(seconds) || seconds < 4 || seconds > spec.max_seconds)
    throw new Error("Set duration_seconds to an integer from 4 to " + spec.max_seconds);
  if (typeof body.prompt !== "string" || !body.prompt.trim()) throw new Error("Include a prompt.");
  if (!["text_to_video", "image_to_video", "video_to_video"].includes(String(body.mode)))
    throw new Error("Choose a documented video mode.");
  for (const field of ["input_images", "input_videos", "audio_input", "frame_images", "input_references"]) {
    const urls = body[field] ?? [];
    if (!Array.isArray(urls)) throw new Error(field + " must be an array.");
    for (const url of urls) {
      const parsed = new URL(url);
      if (parsed.protocol !== "https:" || !parsed.hostname) throw new Error("Use HTTPS media URLs.");
      if (live && parsed.hostname.endsWith(".invalid")) throw new Error("Replace placeholder media URLs before submission.");
    }
  }
}

export function estimate(body: Settings, refSeconds?: number) {
  checkRequest(body);
  const hasVideo = Array.isArray(body.input_videos) && body.input_videos.length > 0;
  const maximum = rates.models[String(body.model)].max_seconds;
  if (hasVideo && (refSeconds === undefined || !Number.isInteger(refSeconds) || refSeconds < 2 || refSeconds > maximum))
    throw new Error("Pass the total whole seconds of reference video (2–" + maximum + ").");
  if (!hasVideo && refSeconds !== undefined) throw new Error("Reference seconds require input_videos.");
  const duration = Number(body.duration_seconds) + (refSeconds ?? 0);
  const rate = rates.models[String(body.model)][hasVideo ? "video_input" : "output"][String(body.resolution)];
  return { estimated_credits: duration * rate, billed_seconds_estimate: duration,
    settlement_reference_usd: Number((duration * rate * rates.settlement_usd_per_credit).toFixed(2)),
    rates_checked: rates.checked };
}

function jobFrom(data: unknown): Job {
  const job = (data as {job?: Job} | null)?.job;
  if (!job || typeof job.id !== "string" || !job.id || typeof job.status !== "string" || !job.status)
    throw new Error("Expected {job: {id, status}}.");
  return job;
}
function summary({ id, status, credits_reserved, error_message }: Job) {
  return { id, status, credits_reserved, error_message };
}

export async function submit(body: Settings, receipt: string, request: RequestFn = api) {
  checkRequest(body, true);
  if (request === api && !process.env.CALLIRRA_API_KEY) throw new Error("Set CALLIRRA_API_KEY first.");
  const file = await open(receipt, "wx", 0o600);
  try {
    await file.writeFile("submission started\n");
    await file.sync();
    try {
      const job = jobFrom(await request("POST", "/v1/videos", body));
      console.error("Accepted job ID:", job.id);
      await file.writeFile(job.id + "\n");
      await file.sync();
      return summary(job);
    } catch (error) {
      throw new Error("Submission outcome needs review (" + error + "). Keep the receipt. Check owned jobs with 'list' before any further submission.");
    }
  } finally {
    await file.close();
  }
}

export async function poll(id: string, wait: boolean, timeout = 900_000, interval = 5000, request: RequestFn = api) {
  if (!id || id === "." || id === "..") throw new Error("Use the accepted job ID.");
  const deadline = performance.now() + timeout;
  for (;;) {
    const job = jobFrom(await request("GET", "/v1/videos/" + encodeURIComponent(id)));
    if (job.id !== id) throw new Error("Response job ID does not match.");
    if (!wait || terminal.has(job.status)) return summary(job);
    const remaining = deadline - performance.now();
    if (remaining <= 0) throw new Error("Polling timed out. Resume with the same ID: " + id);
    await new Promise(resolve => setTimeout(resolve, Math.min(interval, remaining)));
  }
}

async function main([command, arg, extra, ...rest]: string[]) {
  const usage = "estimate FILE [REFERENCE_SECONDS] | submit FILE NEW_RECEIPT | status ID | resume ID | models | list | usage";
  if (rest.length) throw new Error(usage);
  if (command === "estimate" && arg) return estimate(JSON.parse(await readFile(arg, "utf8")), extra === undefined ? undefined : Number(extra));
  if (command === "submit" && arg && extra) return submit(JSON.parse(await readFile(arg, "utf8")), extra);
  if ((command === "status" || command === "resume") && arg && !extra) return poll(arg, command === "resume");
  const paths: Record<string, string> = { models: "/v1/models", list: "/v1/videos?limit=20", usage: "/v1/usage?limit=20" };
  if (Object.hasOwn(paths, command) && !arg) return api("GET", paths[command]);
  throw new Error(usage);
}
if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  try {
    const result = await main(process.argv.slice(2));
    console.log(JSON.stringify(result, null, 2));
    if (["failed", "cancelled", "expired"].includes((result as Job)?.status)) process.exitCode = 1;
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
