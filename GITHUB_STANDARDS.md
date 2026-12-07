# GitHub 仓库与提交规范（Trendee AIGC 笔试单仓库标准）

本规范适用于将 **第一题（GEO 内容生成工作流）** 与 **第二题（多模态配图与 100 SKU 扩展）** 整合在同一 Git 仓库中的开发、测试与最终交付流程。

---

## 1. 标准单仓库目录结构

采用单一仓库（Monorepo 风格）统一管理数据、代码、测试与交付产物，确保评审者 `git clone` 后可一键复现：

```text
trendee-aigc-assessment/
├── README.md                     # 核心方案说明、运行指南、100 SKU 架构图、Demo 提纲
├── GITHUB_STANDARDS.md           # 本规范文档
├── .gitignore                    # 严格屏蔽 .env、缓存与临时文件
├── .env.example                  # 环境变量占位符（严禁填写真实 Key）
├── requirements.txt              # Python 依赖清单
├── data/                         # 原始输入数据（两题共用）
│   ├── AIGC_LUMA_product.json
│   └── AIGC_ORBIT_product.json
├── src/                          # 核心工程源码
│   ├── schemas.py                # Pydantic 动态数据模型与 JSON-LD 结构
│   ├── prompts.py                # 拆分的生成、核查与去“AI味” Prompt 模板
│   ├── validators.py             # 确定性规则校验器（字数、FAQ、Schema、黑名单）
│   ├── graph.py                  # 第一题：LangGraph 6 节点内容生成工作流
│   ├── cli.py                    # 统一命令行入口
│   └── image_pipeline.py         # 第二题：动态生图 Prompt 组装、Pillow 水印与对比图拼接
├── tests/                        # 自动化测试与评估
│   ├── test_validators.py        # 单元测试
│   └── run_eval.py               # 一键运行 LUMA 3 类测试 + ORBIT 跨品类验证
└── deliverables/                 # 最终交付产物归档
    ├── eval_summary.md           # 自动化测试汇总报告
    ├── luma_output/              # LUMA Blog, PDP, Meta/JSON-LD, 事实溯源, 去AI味对比
    ├── orbit_output/             # ORBIT 跨品类无缝运行结果
    └── images/                   # 第二题最终 2 张成图、V1/V2 对比图及 metadata.md
```

---

## 2. Commit Message 规范（Conventional Commits）

所有提交信息必须遵循 `<type>(<scope>): <subject>` 格式：
- 使用**英文小写**、祈使句，长度不超过 72 个字符，末尾不加句号。
- 每次提交保持**原子化**（一个 Commit 只做一件明确的事）。

### Type 定义

| Type | 说明 | 示例 |
| :--- | :--- | :--- |
| `feat` | 新增工作流节点、核心功能或脚本 | `feat(graph): add fact_check_and_qa node with retry loop` |
| `fix` | 修复 Bug、Schema 漏洞或幻觉问题 | `fix(validators): omit offers in Product JSON-LD when price is missing` |
| `test` | 添加单元测试或 3 类场景评估脚本 | `test(eval): add unsupported claim and missing data test cases` |
| `docs` | 更新 README、架构图或规范文档 | `docs(readme): add 100 SKU scaling architecture and demo guide` |
| `refactor` | 重构代码或拆分 Prompt（不改外部行为） | `refactor(prompts): isolate de-ai polish rules from draft generation` |
| `chore` | 初始化仓库、配置依赖、更新 `.gitignore` | `chore(init): scaffold repository structure and add .env.example` |
| `assets` | 提交最终配图、对比图与图片元数据 | `assets(images): add final LUMA banner, PDP image, and v1-vs-v2 comparison` |

**推荐 Scope**：`init` / `schemas` / `validators` / `prompts` / `graph` / `cli` / `eval` / `images` / `readme`。

---

## 3. 分支管理与阶段性提交策略

避免在截止前一次性 `Initial commit` 塞入全部文件，建议按开发阶段推进，体现真实的工程演进过程：

1. **`main` 分支**：始终保持可运行、测试通过的稳定状态。
2. **推荐阶段性分支（开发完即合并回 `main`）**：
   - `feat/phase1-core-validators`：目录初始化、`.gitignore`、`schemas.py`、`validators.py` 及单元测试。
   - `feat/phase2-langgraph-workflow`：`prompts.py`、`graph.py`（含去“AI味”润色与事实核查回环）、`cli.py`。
   - `feat/phase3-eval-and-cross-category`：`run_eval.py`，跑通 LUMA 3 类测试与 ORBIT 跨品类验证。
   - `feat/phase4-multimodal-pipeline`：`image_pipeline.py`、最终成图与 V1/V2 对比、`metadata.md`、100 SKU 架构文档。
3. **最终交付打标签（Release Tag）**：
   ```bash
   git tag -a v1.0.0 -m "release: complete Trendee AIGC assessment deliverables"
   git push origin main --tags
   ```

---

## 4. 安全红线与 `.gitignore` 规范

> **严禁将任何真实 API Key（OpenAI / Gemini / DeepSeek / Flux 等）写入代码或提交至 Git 历史。**

仓库初始化时必须第一时间创建 `.gitignore`：

```gitignore
# Environment & Secrets (CRITICAL)
.env
.env.local
.env.*.local
*.key
*.pem

# Python
__pycache__/
*.py[cod]
*$py.class
.venv/
venv/
.pytest_cache/
.mypy_cache/

# IDE & OS
.vscode/
.idea/
.DS_Store
Thumbs.db

# Temp / Unprocessed Media
deliverables/images/raw/
*.tmp
```

### Push 前强制安全自检命令
在每次 `git push` 或打包 ZIP 前，务必在终端执行以下命令确认无密钥泄露：

```bash
git status
git grep -iE "(sk-|AIza|api_key\s*=\s*['\"][^'\"]+)" || echo "Clean: no secrets found"
```

---

## 5. 最终提交自检清单（Submission Checklist）

在向 `career@trendeetech.cn` 发送邮件前，请逐项核对：

- [ ] **安全性**：仓库及 Git 历史中无 `.env` 文件与真实 API Key，已提供 `.env.example`。
- [ ] **可复现性**：在全新虚拟环境中按 `README.md` 步骤执行 `pip install -r requirements.txt` 与运行命令无报错。
- [ ] **第一题产物**：已包含 LUMA 的 Blog、PDP、Meta、JSON-LD、≥5 条事实溯源、3 类测试结果、≥2 组去“AI味”英文对比，以及 ORBIT 跨品类完整输出。
- [ ] **第二题产物**：已包含 2 张最终成图（16:9 白色通勤/旅行 + 1:1 浅蓝色宽松长袖，含“AI视觉示意”标注）、≥1 组 V1→V2 对比图、完整 Prompt/参数/Caption/Alt Text，以及 `README.md` 中的 100 SKU 扩展方案。
- [ ] **视频 Demo**：已录制 5 分钟左右本人配音的实操录屏（包含工作流运行、LUMA/ORBIT 切换演示、GEO 与质检结果展示）。