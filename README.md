# runninghub-fashion-model-recaster

版本 **2026.11.28** · 发布日期 2026-11-28 · 入口 [SKILL.md](SKILL.md)

## 用途

先逐图、逐版设计不同的虚构成年模特身份，再用 RunningHub 生图。保留原动作、原穿搭、配饰、场景及原摄影关系。

## 在 Codex 中调用

将仓库中的 Skill 文件夹放入 Codex 的 skills 目录，确认入口为 `SKILL.md`。在新对话中复制下面的指令并替换占位内容。

```text
使用 $runninghub-fashion-model-recaster。处理「原图目录」，每图生成 3 个不同成年形象。保留动作、衣服和场景，交付实际提示词及对照页。
```

## 输入与交付

原图放目标目录根层，提供或沿用每图版数、输出路径和模型参数。逐版设计具体脸型、五官、肤色和发型。

Python、Pillow、requests，`RUNNINGHUB_API_KEY`。默认 RunningHub Sunburst 2.5 官方版，3:4、2K、max。

