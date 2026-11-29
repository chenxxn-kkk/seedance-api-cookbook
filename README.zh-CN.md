# Seedance API 示例手册

用 Callirra 的 Seedance 2.5 生成视频，拿到任务 ID 后可以断线续查。Python、TypeScript 和 curl 共用请求 JSON；示例包括文生视频、首帧图生视频、视频参考和 2.0 Fast。这份手册由 Callirra 维护。[English](README.md)

## 离线试算

在本目录运行。Python 需要 3.9 或更新版本。TypeScript 可由 Node 22.18+ 或 24+ 直接运行。curl 示例支持 POSIX shell 和 Windows Git Bash，需 curl 7.76+ 与 Python 3.9+。脚本依次检测能运行的 `python3` 和 `python`，也可用环境变量 `PYTHON` 指定解释器。

```sh
python cookbook.py estimate examples/text.json
node cookbook.ts estimate examples/image.json
python cookbook.py estimate examples/reference-video.json 5
```

| 场景 | 请求设置 | 标准版 720p，输出 5 秒 |
| --- | --- | ---: |
| [文生视频](examples/text.json) | `text_to_video`，16:9 | 60 积分 |
| [首帧图生视频](examples/image.json) | `image_to_video`、`seedance_mode: "first_frame"`、`input_images`、自适应比例 | 60 积分 |
| [参考视频](examples/reference-video.json) | `video_to_video`、`input_videos` | 输入另有 5 秒时共 70 积分 |

参考视频命令末尾的 `5` 是素材总秒数，仅用于本地估价。文生与图生按输出 5 秒 × 12 积分计算；参考视频按输入加输出共 10 秒 × 7 积分计算。

## 提交与恢复

Callirra 要求 Seedance 2.x API 账号有有效的 Starter 或更高订阅。在服务端环境中设置 `CALLIRRA_API_KEY`，然后运行 `python cookbook.py models` 或 `node cookbook.ts models` 查看账号可用模型与能力。这里采用标准版 `seedance-2.5`，另一路线 `seedance-2.5-wide` 单独计价。图生与参考视频请先复制文件，把 `.invalid` 替换成平台可访问、你有权使用的 HTTPS 素材地址。参考视频可用 2–30 秒 MP4/MOV。[开发者接口](https://callirra.com/docs/developer-api) · [套餐](https://callirra.com/pricing)

估价器支持四款标准版及其对应的 `-wide` 路线，共八个 ID。2.5 支持 4–30 秒、480p 至 1080p；2.0 标准版 `seedance-2` 支持 4–15 秒及 480p、720p、1080p、4k；2.0 Fast（`seedance-2-fast`）和 Mini（`seedance-2-mini`）支持 4–15 秒、480p 或 720p。三种 2.0 标准路线的 720p 无参考视频单价依次为 9、6、3 积分/秒。可运行 `python cookbook.py estimate examples/fast.json`，结果为 30 积分。

每次只选一种客户端执行 `submit`，它会发起一次收费任务。以下命令共用同一回执格式。图生与参考视频把文生 JSON 换成修改好的请求文件即可。

| 客户端 | 提交一条 | 按 ID 等待完成 |
| --- | --- | --- |
| Python | `python cookbook.py submit examples/text.json cup.receipt` | `python cookbook.py resume JOB_ID` |
| TypeScript | `node cookbook.ts submit examples/text.json cup.receipt` | `node cookbook.ts resume JOB_ID` |
| curl | `sh curl-video.sh submit examples/text.json cup.receipt` | `sh curl-video.sh resume JOB_ID` |

提交前，程序会独占新建回执文件。提交成功后，第二行保存任务 ID。网络中断时用 `status JOB_ID` 查询一次，或用 `resume JOB_ID` 每 5 秒查询一次，最长约 15 分钟。超时后可继续用同一 ID 查询。PowerShell 示例：

```powershell
$jobId = (Get-Content -LiteralPath cup.receipt)[1]
python cookbook.py resume $jobId
```

回执只有第一行表示服务器可能已受理，但本地没有取得 ID。运行 `python cookbook.py list` 查看最近的自有任务，也可在网站查看视频历史，再按匹配的 ID 恢复。另建回执重复提交会产生另一条收费任务。终态包括 `completed`、`failed`、`cancelled`、`expired`。通过 `python download.py JOB_ID cup.mp4` 下载成片。客户端仅向 Callirra 的 content 接口发密钥，后续 HTTPS 媒体重定向使用无密钥请求，终端不显示签名链接。

## 价格与实际账单

2026 年 11 月 29 日查得的 2.5 积分单价如下。每格为“仅输出 / 含参考视频”的每计费秒积分数。[官方价目](https://callirra.com/advantages/seedance) · [用量计算器](https://callirra.com/credit-costs)

| 路线 | 480p | 720p | 1080p |
| --- | ---: | ---: | ---: |
| 标准版 | 5 / 3 | 12 / 7 | 21 / 13 |
| Wide 版 | 8 / 5 | 18 / 11 | 45 / 27 |

离线结果按每积分 0.01 美元展示结算参考值。实际每积分成本取决于订阅、付款和额度利用率。提交前可在生成器确认当前报价，提交后 `credits_reserved` 表示预留积分。运行 `python cookbook.py usage` 或 `node cookbook.ts usage`，查看用量记录里的 `cost_credits`，并与账户账单核对。

## 自测

```sh
python -m unittest discover -s tests -v
node --test tests/cookbook.test.ts
sh tests/test-curl.sh
```

测试使用模拟任务，覆盖断线、轮询、重复提交防护与估价。未使用账号密钥或创建收费视频。接口响应与终态来自供应商公开 SDK，字段与场景经过生成器配置交叉核对。[客户端实现](https://unpkg.com/@callirra/client@0.2.1/dist/index.js) · [返回类型](https://unpkg.com/@callirra/client@0.2.1/dist/index.d.ts) · [模型界面](https://callirra.com/seedance2.5)

[MIT 许可证](LICENSE)
