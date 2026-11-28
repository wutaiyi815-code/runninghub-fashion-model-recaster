# RunningHub Sunburst 调用与恢复

本流程通过已验证的 Sunburst 原生异步接口执行，不是 OpenAI-compatible `/images/edits`。

|用途|地址／字段|
|---|---|
|基础地址|`https://www.runninghub.ai/openapi/v2`|
|编辑提交|`POST /rhart-image-g-2.5-official-token/sunburst/edit`|
|查询|`POST /query`，`{"taskId":"EXISTING_TASK_ID"}`|
|上传|`POST /media/upload/binary`，multipart 字段 `file`，读取 `data.download_url`|
|鉴权|`Authorization: Bearer <RUNNINGHUB_API_KEY>`，环境变量读取|
|输入|`imageUrls` 数组，1–16 张，每张最多 50 MB|
|提示词|`prompt`，2–32000 字符|
|默认参数|`aspectRatio: 3:4, resolution: 2k, quality: max, background: auto, outputFormat: png`|

此契约依据用户提供的官方导出文档和本次真实批次。之后接口变化时，以用户新提供文档或官方说明核对，不能猜替代路径。一般资料可对照同级 skill `runninghub/references/nb21-sunburst.md`；本技能运行不依赖导入该目录代码。

## 上传

本次部分原 WEBP 的 Data URI 被拒绝：`1007 Invalid image format`，taskId 为空。有效路线是**原图快照解码后等像素 PNG → 官方 multipart 上传 → imageUrls URL**。本技能默认这条路线，不将“所有 WEBP 永远不支持”当作事实。

快照保留原始字节。输入衍生 PNG 不缩放、不裁切、不压缩纹理；仅规范显示方向（如有 EXIF），验证规范后的 RGBA 像素及尺寸一致。透明通道保留，不主动去背景。每源上传一次，由三版复用 URL；缓存是任务临时恢复文件，不拷进 skill。URL 文档有效期一天，缓存过期重新上传原快照，**不重提已受理生图任务**。

## 异步和计费安全

- 最多 5 个在途生成任务；上传／查询也使用有界网络超时。默认 12 秒查询一次只是本地实现选择，并非官方规定。
- 提交前保存 `submitting`、实际 prompt 的 SHA256、参数和时间；HTTP 返回 taskId 后立刻保存到 job 和独立恢复响应，再轮询。`QUEUED/RUNNING` 是非终态；`SUCCESS/FAILED` 为终态。结果 URL 临时有效，成功就下载。
- taskId 非空的 job 只能查询／下载，任何网络中断、查询超时、外层工具丢回调都不能当成“没提交”。中断后 `run` 优先恢复这些任务。`submitting/submission_uncertain` 且无 taskId 时先检查已落盘响应、原进程和服务方记录；没有证据不再提交。
- HTTP 200 也可能是失败。无 taskId 的明确错误如 `1007` 输入无效或 `605` 余额不足，要停止新提交并报告具体原因，已经受理的任务继续完成。仅在问题已实际解决后重置无 taskId 的明确拒绝项。认证错误不暴力重试，内容审核失败不绕过。
- 每次等待 ≤60 秒，用户进度更新 ≤60 秒。三次无新事件审计最新查询和真实进程命令行，区分仍在运行、断网、认证、回调丢失和进程退出。
- 先落本地恢复记录再镜像共享目录。镜像失败不丢 taskId、不重做付费任务；恢复后补同步。运行进程通过 pid 与命令行核验，不能按所有 python 进程批量结束。
- 费用只读 `usage.consumeMoney`，为空才回退到 `usage.thirdPartyConsumeMoney`；保留原始字段与非空数量。不同时相加两个替代字段，不把空值当免费，不声称服务方退了失败费用。

## 启动方式

只使用当前用户提供的凭据或当前环境中已配置的 `RUNNINGHUB_API_KEY`。不要从旧批次、聊天归档或其他账户搜集密钥，也不要固化本次密钥。

使用继承了该环境变量的 Python 进程运行命令；若在 Node REPL 启动进程，用 `spawn` 的 `env` 传入，`windowsHide:true`，`stdio:'ignore'`，记录 PID，随后清理父端临时凭据变量。不要拼接含密钥的 PowerShell 命令，亦不要把 stdout/stderr pipe 无人消费地留给后台进程；运行信息由 `runtime_status.json` 和 `generation_events.jsonl` 获取。

`run` 需要计划已记录当前生成授权；缺凭据则报告确切缺项。确认充值后执行 `resume-rejected --code 605`，再 `run`。这个复位命令只处理没有 taskId 的明确 605 拒绝，不退款、不充值、不重跑成功任务。
