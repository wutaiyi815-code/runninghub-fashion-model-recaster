# 人设设计与英文提示词

## 发型边界

禁止：爆炸头、蓬松球形或云团轮廓、Afro／round puff／halo puff，以及短款浓密紧密细卷构成的圆顶轮廓。用户明确排除的例子是 `short black sculpted natural afro with dense fine coils, an oval crown and closely tapered sides`。两侧修短不使它合格；换写成 compact rounded fine coils 也不合格。

可用的差异方向：侧梳低蓬松短发、直发波波头、微卷齐颌发、后置长直发、自然大波浪、松散较大卷度、贴头辫、长细辫、辫发波波头、低马尾、后置发髻。松卷也不能蓬成球形。短发不是必须；没有统一默认肤色、发色、脸型、族裔或审美类型。

发型描述只写正向具体设计，不在 `hairstyle` 字段堆否定词。渲染器另加一句禁止发型的英文约束。禁令与肤色无关；`Afro-Caribbean Black woman` 属于可用的虚构族裔设定，不能因为其中的 Afro 字样而误判为发型违规。程序只扫描正向发型字段，但最终按成图视觉判断。

## 三段结构

1. 明确角色、女性／男性呈现、虚构族裔／人种、19–22 岁、唯一主导气质，具体写脸型、五官比例、眉眼、鼻唇、肤色和发型。保留原表情，不靠改变动作体现气质。
2. 简洁保留总则，加**这张图**必要的姿态和配饰约束，如“右手在背后不可见”“墨镜镜片保持不透明”“黑发箍保留”“高立领不是兜帽”。本段加入 `Do not use afro, rounded puff or dense short fine-coil hairstyles.`；不要把禁令写成替代具体发型的唯一指令。
3. 固定精简收尾（用户已确定的皮肤／真实感结构）：

> Change only facial identity, hair and the exposed skin appearance needed to match the new complexion. Match the new face, neck, shoulders, chest, abdomen, arms, hands, fingers and all visible legs to one natural coherent skin tone and compatible skin texture, preserving the original highlights, cast shadows and contact shadows. Create a genuinely different recognizable person rather than merely smoothing, beautifying or de-aging the original face. Retain visible pores, fine skin texture and subtle natural asymmetry; avoid plastic skin or a repeated generic beauty template. Professional photorealistic fashion photography.

不要把第三段再扩回整套服装／动作长清单。API 参数放计划和请求体，不在成图加文字。每次请求输出一张编辑照片，不做三版拼图。

## designs.json

数组一项对应原图的一版。每个实际被重新选角的人都列在 `subjects` 中，角色和性别映射三版一致；背景路人不擅自重新选角。`people_count` 包含画面全部人物，`subjects` 是需要换身份的人。`preservation_notes` 用英文记录看图得到的具体约束，所有版本都为 `pose_mode: original`。

```json
[
  {
    "source_id": "s0001",
    "variant": 1,
    "people_count": 1,
    "pose_mode": "original",
    "primary_style": "沉静时尚",
    "title_cn": "侧梳深棕短发／浅橄榄菱形脸",
    "preservation_notes": "Keep the head and gaze toward image-left, both original hand gestures, the same knee angles and boot contacts. Keep the black handbag in the original hand and at its original height.",
    "subjects": [
      {
        "role": "main model",
        "gender": "female",
        "age": 21,
        "ethnicity": "Lebanese Arab",
        "facial_features": "light olive skin, a slim diamond face, gently angular cheekbones, deep-set hazel almond eyes, straight dark brows, a medium straight nose and a softly full lower lip",
        "hairstyle": "a dark-brown low-volume side-swept ear-length crop with a neat nape and separated smooth strands"
      }
    ]
  }
]
```

其余版本必须由看图后独立构思，不把此示例作为整批默认模板。族裔不是固定四选一；写清具体新选角即可。可用 `Chinese East Asian`、`Nordic White`、`West African Black`、`Persian`、`mixed Peruvian Latina` 等自然准确描述；不要声称这些来自对原人物种族的识别。

## 语义审查

- 同图三版同时比较：脸型／比例、眉眼、鼻唇、肤色、头发长度／结构／质感的组合必须明显不同，不只换发色。
- 整批比较脸与头发组合，防止跨图复制。程序只能找完全相同文本，不能证明语义或视觉差异。
- 六种风格的“感性迷人”使用自然的成年时装表现，不增加裸露、情色化或夸张表情。
- 遇到帽子等遮挡，设计实际露出的头发，保留帽子；不能删除配饰换取差异。看不到的眼睛不要求摘墨镜展示。
- 19–22 为虚构设定，成图应有年轻成年质感；不能保证从照片验证精确年龄或真实族裔。
