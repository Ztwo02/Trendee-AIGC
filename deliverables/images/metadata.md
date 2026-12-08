# LUMA Everyday Linen Shirt 图片交付

已渲染并归档 V2 成图及 V1/V2 对照。

生成工具为 Codex ImageGen。模型版本以生成工具记录为准。

每张成图保留右下角半透明标注 **AI Visual Illustration | AI视觉示意**。两个版本的建议 Seed 相同，实际使用值按工具记录。

[结构化 Prompt 与参数](prompts.json) · [V1/V2 对比图](comparison_v1_vs_v2.png)

## Blog 横幅 / Blog banner

- 画幅 16:9，成图 1536×864。建议 Seed 为 495483127。
- Style · Photoreal editorial photography with neutral color and credible materials.
- Caption · White LUMA Everyday Linen Shirt during a morning rail commute.
- Alt text · A commuter wearing the white LUMA linen shirt in a sunlit rail concourse.
- V1 诊断 · Compare the pressed first pass with the revised rendering for visible linen slub, natural creasing and believable drape.
- V2 改进 · Keep the commuter, lighting and White color. Resolve woven linen fibers, natural slub texture and gentle creases while preserving the relaxed shape.
- [带水印的 V2 成图](blog_banner.png)

### V1 Prompt

- 原图 `blog_banner_v1.png` · 1672×941 · SHA-256 `f72b4301d4fe6846530620f4d00fb500b3db2f894ad2c06d9a7f6207c061797a`
- 实际画面观察 · 白色衬衫两袖卷起，前襟织纹可见，但袖口与完整袖长难以核对。局部窗光使肩部略显透薄。
- 实际 Seed · 生成工具未报告

~~~text
Use case: photorealistic-natural
Asset type: 16:9 English buying-guide banner.
Scene: Contemporary city rail concourse in soft morning daylight, distant architecture softly out of focus, with a small unobtrusive travel bag.
Subject: One fictional adult commuter wearing the White LUMA Everyday Linen Shirt, a gender-neutral 100% linen long-sleeve shirt with a relaxed fit.
Framing: One continuous wide horizontal photograph, commuter in the middle-right viewed from mid-thigh up, open concourse space on the left, all garment details within the central 16:9 safe crop.
First-pass styling: Clean, slightly pressed white fabric with a fairly smooth surface and modest folds. Keep the garment recognizably linen and let the shirt be the focus.
Light and finish: Neutral color, window daylight, natural skin texture and plausible hands, quiet editorial realism.
Avoid: Visible text, logos, lettering, watermarks, collages, extra people in the foreground, plastic skin, exaggerated tailoring, CGI gloss.
~~~


### V2 Prompt

- 原图 `blog_banner_v2.png` · 1672×941 · SHA-256 `0a040b86d170b6793917615793b3911d9124d5263d0cadb2565bb7fb5cb7c56f`
- 输入参考 · blog_banner_v1.png (AI-generated edit target)
- 实际画面观察 · 两袖落至腕部，袖口纽扣可见，肘部与下摆呈现自然折痕。保留车站窗光、通勤包和人物构图。
- 实际 Seed · 生成工具未报告

~~~text
Use case: precise-object-edit
Asset type: Final 16:9 editorial buying-guide banner.
Input image 1: V1 edit target. Preserve the fictional commuter's identity, the station architecture, daylight, framing, bag and color balance.
Change the white LUMA Everyday Linen Shirt to show its relaxed long-sleeve cut more clearly. Extend both sleeves to the wrists and keep clean button cuffs visible. Preserve the white color, collar, buttons and hem structure.
Fabric revision: Midweight natural white linen with visible fine woven fibers and subtle slubs, gentle irregular creases at the elbows and waist, and loose drape across the torso. Keep enough cloth opacity that the texture reads as linen rather than sheer gauze.
Output: A single realistic wide 16:9 photograph with the original open space on the left. Keep skin and hands natural. No logos, visible text or baked-in watermark.
~~~


## PDP 主图 / Product detail

- 画幅 1:1，成图 1024×1024。建议 Seed 为 786689024。
- Style · Photoreal catalog photography with neutral color and a natural finish.
- Caption · Light Blue LUMA Everyday Linen Shirt photographed as a studio illustration with its collar and cuffs visible.
- Alt text · A light blue, relaxed-fit long-sleeve linen shirt shown from the front on an off-white background.
- V1 诊断 · Compare the structured first pass with the revised shape and weave, especially at the shoulders, cuffs and hem.
- V2 改进 · Keep the light blue color, collar, cuffs and full sleeves. Add ease through the body, a softly dropped shoulder, natural drape and visible woven linen fibers.
- [带水印的 V2 成图](pdp_image.png)

### V1 Prompt

- 原图 `pdp_image_v1.png` · 1254×1254 · SHA-256 `dd942122d86a54e194d13936b05e9c28cd4b73d61312a78861d8a893f73ff67f`
- 实际画面观察 · 浅蓝色、纽扣和袖口清晰，衣身两侧较直，下摆较紧实，织纹均匀。
- 实际 Seed · 生成工具未报告

~~~text
Use case: product-mockup
Asset type: Square English product-detail hero image.
Scene: Warm off-white seamless studio background, soft diffused studio light with a quiet contact shadow.
Subject: One pale Light Blue LUMA Everyday Linen Shirt, gender-neutral long sleeve, 100% linen and relaxed fit. Show restrained color, a classic plain collar and cuffs, visible front placket and hem.
Framing: Front-facing ghost-mannequin studio photo, single garment centered, fully in frame and surrounded by margin, sleeves slightly angled away from the torso, collar and both cuffs visible.
First-pass styling: Tidy and lightly pressed, with a comparatively straight, slightly structured presentation and understated linen grain.
Avoid: Any model or mannequin hardware visible, hanger, visible text, logos, props, watermark, collage, patch pockets, rolled sleeves, deep saturation, synthetic shine.
~~~


### V2 Prompt

- 原图 `pdp_image_v2.png` · 1254×1254 · SHA-256 `7944f570299ae86b5547132bfbffa8c405851b0bfb1b596a2eb4bc41e40607d5`
- 输入参考 · pdp_image_v1.png (AI-generated edit target)
- 实际画面观察 · 落肩缝线和更宽的衣身让宽松版型更易辨认。下摆自然起伏，浅蓝亚麻织纹和两侧袖口保持清晰。
- 实际 Seed · 生成工具未报告

~~~text
Use case: precise-object-edit
Asset type: Final square studio product-detail hero.
Input image 1: V1 garment and studio edit target. Keep the product front-facing, the exact light sky-blue shade, full sleeve length, simple collar, cuffs, button placket, warm off-white backdrop and centered square framing.
Revise the silhouette and cloth. Give the same unisex linen shirt a noticeably relaxed body with more side ease, softly dropped shoulder seams and a naturally draped, gently undulating hem. Keep both cuffs and the full outline visible with clear margins. Add credible fine woven linen slubs, slight variation in the threads and gentle creases from gravity near the sleeve and hem. Keep the shirt neat enough for a PDP, with a matte natural finish.
Use soft studio light and the original quiet shadow. No pockets, visible mannequin, hanger, logos, text or baked-in watermark.
~~~
