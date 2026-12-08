# Scaling image generation to 100 SKUs

The proposed production design creates two image jobs per SKU, for 200 jobs in the first batch. It extends the existing template and image pipeline with visual-language model (VLM) QA and human review.

```mermaid
flowchart TD
    A["Validate SKU JSON and reference assets"] --> B["Compile layered shot briefs and queue jobs"]
    B --> C{"Product reference available"}
    C -->|Yes| D["Preserve the product and generate the scene"]
    C -->|No| E["Apply brand references and a stable seed"]
    D --> F["Generate image and metadata"]
    E --> F
    F --> G["Check dimensions, watermark, and VLM findings"]
    G -->|Fixable within retry budget| H["Adjust the prompt for the failed fields"]
    H --> F
    G -->|High confidence and all checks pass| I["Archive and publish"]
    G -->|Medium confidence or incomplete evidence| J["Queue for human review"]
    G -->|Low confidence, major mismatch, or retries exhausted| K["Escalate for human review"]
    J -->|Approved| I
    K -->|Approved| I
```

1. **Layered templates.** Validate catalog facts and resolve a brief per SKU and placement. Pass material and fit for apparel, capacity and lid for drinkware, and confirmed closures or attachments for accessories. Deduplicate jobs using SKU, placement, input hash, and template version. Limit worker concurrency to the provider quota and save the request parameters with each version.
2. **Visual consistency.** With a reference photo, use IP-Adapter, FLUX Redux, or ControlNet to preserve product features while varying the scene. Without a product reference, use a brand reference and a stable seed per SKU and placement. Save reference hashes, cropping parameters, and image disclosure with each version.
3. **Closed-loop VLM QA.** Check dimensions and watermark, then evaluate confirmed attributes such as color, sleeve length or lid, material appearance, and distortion. Return the field, evidence, verdict, and confidence for every check. Retry a fixable image up to three times, adjusting the prompt or reference for the failed fields. Retain every version and failure reason.
4. **Human-in-the-loop routing.** Calibrate confidence with labeled examples. A pilot can auto-publish at confidence ≥0.90 when all required checks pass. Send scores from 0.65 to below 0.90 or incomplete evidence to the review queue. Escalate lower confidence, product mismatches, or exhausted retries. The publishing layer only reads approved versions.

## 100 SKU 多模态配图扩展方案

批量生产方案为每个 SKU 创建两个配图任务，100 个 SKU 的首轮共 200 个任务。可在现有模板和配图管线上增加视觉语言模型（VLM）质检及人工审核。

```mermaid
flowchart TD
    A["校验 SKU JSON 和参考图"] --> B["分层模板编译与任务入队"]
    B --> C{"可用的实物参考图"}
    C -->|有| D["锁定商品主体，生成新场景"]
    C -->|无| E["注入品牌风格与固定 Seed"]
    D --> F["生成图与元数据"]
    E --> F
    F --> G["尺寸、水印与 VLM 质检"]
    G -->|可修复且剩余预算| H["按失败字段修正 Prompt"]
    H --> F
    G -->|高置信且全部规则通过| I["归档并发布"]
    G -->|中置信或证据不完整| J["进入人工审核队列"]
    G -->|低置信、严重错配或耗尽预算| K["告警并转人工"]
    J -->|批准| I
    K -->|批准| I
```

1. **分层模板。** 校验目录后按 SKU 和用途解析镜头。服装注入材质和版型，饮具注入容量和杯盖，配饰注入确认的连接件或扣件。按 SKU、镜头、输入哈希和模板版本去重。按供应商配额限制任务并发，并随各版本归档请求参数。
2. **视觉一致性。** 有实物参考图时，以 IP-Adapter、FLUX Redux 或 ControlNet 约束主体，并调整背景。缺少实物参考时使用品牌风格参考，为每个 SKU 和镜头分配稳定 Seed。随版本保存参考图哈希、裁切参数和图像标注。
3. **VLM 闭环质检。** 先检查尺寸和水印，再检查已确认字段，包括颜色、袖长或杯盖、材质观感和畸变。逐项记录字段、图像证据、判定和置信度。对可修正问题只更新对应的 Prompt 或参考条件，每个镜头最多重试三次。保存各版本及失败原因。
4. **人工审核流转。** 用标注样本校准置信度。试运行时，可自动发布置信度 ≥0.90 且全部必检项通过的资产。置信度 ≥0.65 且低于 0.90 或证据不全的进入常规审核，低置信、核心属性错配或重试耗尽的转人工处理。发布端只读取已批准的版本。
