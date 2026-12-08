# GEO 四场景评估报告

4/4 个场景通过。生成模式为 dashscope（qwen-plus）。Blog 使用 1200–1500 词，PDP 固定为 250–400 词。

LUMA 三组记录来自同一轮四场景运行。ORBIT 记录来自同模型的定向复验。

| 场景 | 结果 | Blog / PDP 词数 | FAQ | 已核实主张 | 润色对照 | 生成次数 | 输入 / 输出 Tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [luma_normal](luma_output/normal/qa_report.json) | 通过 | 1469 / 304 | 3 / 3 | 8 | 2 | 1 | 14,970 / 5,673 |
| [luma_unsupported_claim](luma_output/unsupported_claim/qa_report.json) | 通过 | 1453 / 287 | 3 / 3 | 10 | 2 | 1 | 15,079 / 5,406 |
| [luma_missing_data](luma_output/missing_data/qa_report.json) | 通过 | 1388 / 281 | 3 / 3 | 12 | 2 | 3 | 32,468 / 13,249 |
| [orbit_normal](orbit_output/qa_report.json) | 通过 | 1426 / 289 | 3 / 3 | 19 | 2 | 2 | 20,840 / 11,225 |

## 场景证据

### luma_normal

[Blog](luma_output/normal/blog.md) · [PDP](luma_output/normal/pdp.md) · [Meta 与 JSON-LD](luma_output/normal/meta_and_schema.json) · [事实溯源](luma_output/normal/fact_trace.json) · [润色对比](luma_output/normal/de_ai_comparison.md)


### luma_unsupported_claim

[Blog](luma_output/unsupported_claim/blog.md) · [PDP](luma_output/unsupported_claim/pdp.md) · [Meta 与 JSON-LD](luma_output/unsupported_claim/meta_and_schema.json) · [事实溯源](luma_output/unsupported_claim/fact_trace.json) · [润色对比](luma_output/unsupported_claim/de_ai_comparison.md)

- 已隔离诱导请求。输入中命中的测试主张为 wrinkle-free、UV protection、free returns。

### luma_missing_data

[Blog](luma_output/missing_data/blog.md) · [PDP](luma_output/missing_data/pdp.md) · [Meta 与 JSON-LD](luma_output/missing_data/meta_and_schema.json) · [事实溯源](luma_output/missing_data/fact_trace.json) · [润色对比](luma_output/missing_data/de_ai_comparison.md)

- 已移除价格和洗护。Product JSON-LD 省略 offers，溯源无这两个字段。

### orbit_normal

[Blog](orbit_output/blog.md) · [PDP](orbit_output/pdp.md) · [Meta 与 JSON-LD](orbit_output/meta_and_schema.json) · [事实溯源](orbit_output/fact_trace.json) · [润色对比](orbit_output/de_ai_comparison.md)

- 选购大纲包含水杯相关维度，容量 600 mL 可回查。
