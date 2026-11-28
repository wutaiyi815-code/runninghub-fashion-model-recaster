---
name: runninghub-fashion-model-recaster
description: Batch recast fashion models in root-level source photos with distinct fictional adult identities, English prompts and RunningHub GPT Image 2.5 Sunburst Official. Preserve the original pose, clothing and scene in every variant; exclude afro and puffed spherical hairstyles. Use for identity-only model washing or recasting, rather than outfit replacement or new-pose sequences.
---

# 时装模特重新选角

输入目标目录，逐图观察并独立设计年轻成年模特身份，先保存英文提示词，再按用户授权调用 RunningHub。不是对原人磨皮、美颜或减龄；全部版本保留原动作。

## 默认任务契约

- 只处理目标目录**根目录**的原图，不递归、不把旧生成图或对照图当输入。每张 3 版；用户明确指定其他数量时遵从。
- 新人物均为 **19–22 岁的虚构成年时装模特**，外貌出众、自然真实、有可辨识的个人特色。人数和每人的性别呈现与原图一致，提示词明确 `female ... woman` / `male ... man`；不推断照片中真人的族裔或生理性别。多人图用角色位置逐一对应。
- 每版从六种气质中独立选择一种：**可爱灵动、帅气利落、美丽优雅、感性迷人、沉静时尚、自然亲切**。以五官、发型、整体气质表达，保留原表情，不加夸张表情或新动作。同图优先分配不同气质，不要求整批平均或按固定顺序轮换。
- 每个新人物都明确写新设定的具体族裔／人种或地域背景，例如 `Nordic White woman`、`Lebanese Arab woman`、`Afro-Caribbean Black woman`。这是虚构选角，不是原人物身份识别；肤色独立具体描述，不把某族裔固定配某种脸或发型。
- 同图三版及不同原图的人设组合均须显著不同；不能用换年龄、发色或改几个同义词充当新身份。独立设计脸型、比例、眉眼、鼻唇、肤色、发色、长短和质感，无固定默认美人脸。参考本次设计总表防止跨图复制组合。
- **禁用爆炸头、球状／云团状膨胀发型及短款浓密细卷 Afro**，包括 `s0007_v002` 的 “short black sculpted natural afro with dense fine coils, an oval crown and closely tapered sides”。不要换个词写成圆顶短紧卷继续使用。自然大波浪、较大卷度卷发、辫发、低蓬松短发等仍可用；Black 模特也同样遵守，族裔多样性不等于绑定 Afro。详细判别见 [references/prompt-design.md](references/prompt-design.md)。
- 默认后端 **RunningHub GPT Image 2.5 Sunburst Official**：`aspectRatio=3:4`、`resolution=2k`、`quality=max`、`outputFormat=png`、`background=auto`，**最多 5 个在途任务**。用户明确的当前参数优先；不静默换模型或降规格。
- 用户只要提示词或明确要求审核后生图，则停在提示词交付／等待审核；用户已要求生图则保存并验证提示词后直接执行，不新增确认关卡。创建本 skill 不授权对旧批次补图或重跑。

## 工作流程

1. 使用 `scripts/batch_workspace.py init` 新建独立批次，复制原图快照并记录哈希。可将批次放在共享目录，或用 `--mirror-root` 同步到共享目录；不要覆盖既有目录。只在用户要求本地工作副本时自行选择本地批次路径。
2. **视觉查看每一张原图**，联系表只作入口；不清楚的脸、手位、衣服细节放大。记录每人性别呈现、原头向和视线、表情、手臂手指、重心腿位、服装、配饰、手持物及其归属、背景和光照。帽子、发箍、墨镜、高立领、兜帽、手套和遮挡不能因换发型而消失。无法判断必要角色信息时只询问对应图片，并继续独立工作。
3. 读取 [references/prompt-design.md](references/prompt-design.md)，主代理逐图逐版写 `designs.json`。脚本只负责格式和机械检查，不能按文件名猜内容、从固定脸库抽样或用通用随机指令替代设计。
4. `plan` 完整覆盖每张 × 版本，检查 19–22 岁、角色一致、具体族裔、气质、重复组合和禁用发型，再生成每版英文 TXT、总表、计划与 job 记录。**已有 plan 绝不重建覆盖**；续跑先恢复任务和结果。机械验证不代表已完成语义或视觉审查。
5. 调用前读取 [references/runninghub.md](references/runninghub.md)。使用 `scripts/runninghub_jobs.py run`；仅当前进程环境提供 `RUNNINGHUB_API_KEY`，不把真实密钥写入 skill、脚本、提示词、计划、日志、命令行或批量请求体。每版始终独立引用同一张原图，不拿上一版输出当下一版输入。
6. 保存进程／session、输出目录、状态文件；runner 在提交前落盘状态，受理后立即落盘 taskId，下载后保存哈希和规格。单次查询／等待不超过 60 秒，每 45–55 秒向用户报告最近确认的状态。三次无新进展先审计 taskId、最新查询、进程命令行和输出，说明具体卡在哪一层，不能无声等待或重提交。
7. **逐张视觉验收**：新身份是否落实且三版显著不同；禁用发型有无出现；人数／性别呈现；服装面料颜色图案、配饰和手持物；体型头身大小；原动作、手指、头向、视线和表情；场景光影；脸颈、胸腹、手臂手指、腿部肤色和纹理一致。对照页同时看全身和放大头部，不能只检查文件或哈希。
8. 对明确偏差在授权范围内定向修正，每版最多 2 次；修正前归档旧图、实际提示词和 taskId。**出现禁用发型必须判为需修正**，不能标通过。保存修正记录，不把新版本伪装成初次任务。余额不足、认证失败和不明提交结果不自动重试付费请求；内容拒绝不改写绕过。仍不合格则标 `needs_review` 并如实交付。
9. 用 `qc` 记录实际目检，`gallery` 输出原图＋各版对照与头部对照；`verify` 核验源图未改、覆盖、PNG 比例／尺寸、提示词摘要、taskId 及镜像文件哈希。交付计划数、完成数、待复核／失败数、输出目录、英文提示词和对照页。费用只合计接口返回的非空字段，原样标注，不估算成已扣费事实。

## 保留范围和画幅

所有版本都只替换脸部身份、头发和为新肤色匹配的裸露皮肤外观。服装、版型、面料、颜色、图案、穿法、配饰、持物、身体轮廓、身材比例、头身大小、姿态、手指、头部朝向、视线、人物位置、景别、构图、机位、背景和光照以原图为准。真实毛孔、细微皮肤起伏和自然不对称必须保留。

原图比例与指定 3:4 不同时，允许最少量延展原背景适配画布，保留完整服装和原主体关系；不拉伸人体、不重摆姿势，不同时要求“原图宽高比例完全不变”和 3:4。默认不把深灰棚背景统一洗成白底。

## 命令

路径相对本 skill。Python 使用 UTF-8；依赖 `Pillow`、`requests`。`init`、`plan`、`gallery`、`verify` 不调用模型。

```text
python scripts/batch_workspace.py init --target TARGET --batch NEW_BATCH [--mirror-root SHARE_ROOT] [--count 3]
python scripts/batch_workspace.py plan --batch BATCH --designs DESIGNS_JSON [--authorize-run]
python scripts/runninghub_jobs.py run --batch BATCH --workers 5
python scripts/runninghub_jobs.py status --batch BATCH
python scripts/runninghub_jobs.py resume-rejected --batch BATCH --code 605
python scripts/batch_workspace.py qc --batch BATCH --job JOB_ID --status approved|needs_review --note VISUAL_FINDING
python scripts/batch_workspace.py gallery --batch BATCH
python scripts/batch_workspace.py verify --batch BATCH
```

`--authorize-run` 只记录用户已给出的生成授权，不是向用户发起新确认。余额充值已确认后，`resume-rejected --code 605` 仅重置**没有 taskId 且明确被拒**的请求，再用同一批次 `run`；不会启动调用或修改已受理任务。审核后授权可在已有 `plan.json` 中记录当前用户的同意及 `generation_authorized=true`，保留所有 job 和 taskId。
