# Seedance API cookbook

Create a five-second Seedance 2.5 clip with Callirra, save its job ID, and resume polling after an interruption. Python, TypeScript and curl share requests for text prompts, a first frame, a reference video and the 2.0 Fast model. Callirra maintains this cookbook. [中文说明](README.zh-CN.md)

## Try the examples offline

Run commands from this directory. Python 3.9+ uses its standard library. TypeScript runs directly on Node 22.18+ or 24+, with no npm install. The curl example works in a POSIX shell or Windows Git Bash with curl 7.76+ and Python 3.9+. It checks for a working `python3` or `python`. Set `PYTHON` to select a specific interpreter.

```sh
python cookbook.py estimate examples/text.json
node cookbook.ts estimate examples/image.json
python cookbook.py estimate examples/reference-video.json 5
```

The last argument is the total duration in seconds of your source video. It stays local. With the included five-second reference and five-second output assumptions, the third command prints **70 estimated credits**, or **$0.70 at settlement value**. The examples use these request fields.

| Recipe | Request mode | Media fields | 720p, 5-second output |
| --- | --- | --- | ---: |
| [Text](examples/text.json) | `text_to_video` | Prompt and `aspect_ratio: "16:9"` | 60 credits |
| [First-frame image](examples/image.json) | `image_to_video` | `input_images`, `seedance_mode: "first_frame"`, adaptive aspect | 60 credits |
| [Reference video](examples/reference-video.json) | `video_to_video` | `input_videos`, explicit output duration | 70 credits with a 5-second input |

## Connect your account

Callirra requires an active Starter or higher plan for its Seedance 2.x API. Create a developer key in your account and set `CALLIRRA_API_KEY` in the server-side environment. Keep it out of request JSON and source control. Check availability for your account before using a paid command. [Callirra API](https://callirra.com/docs/developer-api) · [Plans](https://callirra.com/pricing)

```sh
python cookbook.py models
# TypeScript equivalent
node cookbook.ts models
```

`GET /v1/models` lists model capabilities. The standard ID for these recipes is `seedance-2.5`. Callirra documents `seedance-2.5-wide` as a separately priced route. Other model families, including `seedance-2-fast`, have different capabilities and rates.

The estimator supports these eight Callirra routes. Wide IDs add `-wide` to the standard ID. The following limits use the November 29 provider model settings. Run `python cookbook.py estimate examples/fast.json` for a 30-credit Fast example.

| Standard model ID | Fixed output length | Resolution choices | Standard 720p credits/s, output / with video |
| --- | --- | --- | ---: |
| `seedance-2.5` | 4–30 s | 480p, 720p, 1080p | 12 / 7 |
| `seedance-2` | 4–15 s | 480p, 720p, 1080p, 4k | 9 / 5 |
| `seedance-2-fast` | 4–15 s | 480p, 720p | 6 / 4 |
| `seedance-2-mini` | 4–15 s | 480p, 720p | 3 / 2 |

For the image or video recipe, copy its JSON, then replace the `.invalid` URL with an HTTPS URL that Callirra can read. The journal and examples accept URLs you provide. Select an image you can use or, for the reference example, an MP4/MOV source of 2–30 seconds. The examples set a fixed 4–30-second output. Confirm current resolution, duration and reference limits in the catalog. [Seedance workspace](https://callirra.com/seedance2.5)

## Submit once and resume by ID

Each **submit** command below sends one billable POST. **Choose one implementation for a given clip.** Set a new private receipt path for each intended generation. The receipt is created exclusively before sending. Its second line holds the accepted ID as soon as the client receives it.

| Implementation | Start one paid job | Check once | Poll until terminal |
| --- | --- | --- | --- |
| Python | `python cookbook.py submit examples/text.json cup.receipt` | `python cookbook.py status JOB_ID` | `python cookbook.py resume JOB_ID` |
| TypeScript | `node cookbook.ts submit examples/text.json cup.receipt` | `node cookbook.ts status JOB_ID` | `node cookbook.ts resume JOB_ID` |
| curl | `sh curl-video.sh submit examples/text.json cup.receipt` | `sh curl-video.sh status JOB_ID` | `sh curl-video.sh resume JOB_ID` |

To use an image or reference clip, pass your edited JSON file in place of `examples/text.json`. All three implementations use the same receipt format. For example, resume a curl submission in TypeScript on a POSIX shell:

```sh
node cookbook.ts resume "$(sed -n '2p' cup.receipt)"
```

PowerShell can read the same receipt with `$jobId = (Get-Content -LiteralPath cup.receipt)[1]`, then `python cookbook.py resume $jobId`. A receipt with only the first line means the outcome is uncertain. Run `python cookbook.py list` or `node cookbook.ts list` to inspect recent owned jobs, or inspect the account's video history. Resume a matching ID. Before deliberately paying for a replacement, reconcile any uncertain job. A second machine or a different receipt path can still create another job.

Polls call `GET /v1/videos/{id}` about every five seconds for up to 15 minutes. A disconnect or timeout leaves the server job running. Start `resume` again with the same ID. Terminal statuses are `completed`, `failed`, `cancelled` and `expired`. The last three produce a nonzero exit. The documented read response uses the following shape, illustrated with fictional values.

```json
{"job":{"id":"job-example","status":"completed","content_url":null,"error_message":null}}
```

Download a completed clip using the accepted ID and a new filename. This command works after submitting with any client. It authenticates the initial Callirra content request, then uses a fresh request without the API key for each HTTPS media redirect. Signed media URLs stay out of terminal output.

```sh
python download.py JOB_ID cup.mp4
```

## Estimate and reconcile the cost

The offline rate snapshot was checked **November 29, 2026**. The table below shows Seedance 2.5. Each cell is credits per billed second. Without a source video, multiply the output duration by the first rate. With a source video, multiply the combined input and output duration by the second rate. The estimator accepts a known whole-second total and does not fetch your media. Use the generator for the current quote. [Callirra credit calculator](https://callirra.com/credit-costs) · [Seedance pricing by route](https://callirra.com/advantages/seedance)

| Route | 480p output / with video | 720p output / with video | 1080p output / with video |
| --- | ---: | ---: | ---: |
| Standard | 5 / 3 | 12 / 7 | 21 / 13 |
| Wide | 8 / 5 | 18 / 11 | 45 / 27 |

The displayed dollar equivalent uses US$0.01 per credit. Your subscription, unused credits and purchase terms determine your effective cash cost. A job's optional `credits_reserved` is a reservation. For actual charges, inspect your account usage and the completed job. These read-only commands return recent usage records with the provider's `cost_credits` values.

```sh
python cookbook.py usage
node cookbook.ts usage
```

## Verification and sources

```sh
python -m unittest discover -s tests -v
node --test tests/cookbook.test.ts
sh tests/test-curl.sh
```

The tests simulate job acceptance, connection loss and terminal states, and check the three example estimates. No paid generation was used to validate this cookbook. For the transport contract and response envelope, see the developer API and version-pinned provider client. For the reference recipes, see the generator's public model settings and request builder as inspected on November 29. [Developer API](https://callirra.com/docs/developer-api) · [Client request implementation](https://unpkg.com/@callirra/client@0.2.1/dist/index.js) · [Response types](https://unpkg.com/@callirra/client@0.2.1/dist/index.d.ts) · [Model settings](https://callirra.com/_next/static/chunks/1999-c5d01ba2c1272b50.js) · [Generator request builder](https://callirra.com/_next/static/chunks/5547-fb7a4e4523d699b0.js)

[MIT license](LICENSE)
