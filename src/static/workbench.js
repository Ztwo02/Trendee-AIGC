"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("run-form");
const scenario = byId("scenario");
const mode = byId("mode");
const runButton = byId("run-button");
const stopButton = byId("stop-button");
const runMessage = byId("run-message");
const download = byId("download");
const tabs = [...document.querySelectorAll('[role="tab"]')];
const steps = new Map([...document.querySelectorAll("[data-node]")].map((step) => [step.dataset.node, step]));
const num = new Intl.NumberFormat("zh-CN");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const reviewFiles = {
  schema: "meta_and_schema.json",
  trace: "fact_trace.json",
  polish: "de_ai_comparison.md",
  qa: "qa_report.json",
};
const pageLabels = { blog: "Blog", pdp: "PDP", blog_meta: "Blog Meta", pdp_meta: "PDP Meta" };
const state = {
  examples: new Map(), run: null, result: null, tab: "preview", page: "blog",
  elapsed: 0, input: 0, output: 0, retries: 0,
};

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content != null) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function duration(ms) {
  return ms >= 1000 ? (ms / 1000).toFixed(2) + " s" : num.format(ms) + " ms";
}

function status(label, kind) {
  byId("run-status").dataset.state = kind;
  byId("status-label").textContent = label;
}

function showMessage(message = "") {
  runMessage.textContent = message;
  runMessage.hidden = !message;
}

function setStep(step, kind, text) {
  step.dataset.state = kind;
  step.querySelector(".step-detail").textContent = text;
}

function updateCount() {
  const complete = [...steps.values()].filter((step) => step.dataset.state === "passed").length;
  byId("step-count").textContent = complete + " / " + steps.size;
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function onNode(event, animateMock) {
  const step = steps.get(event.node);
  if (!step) return;

  if (event.status === "started") {
    setStep(step, "running", "执行中");
    if (animateMock) await delay(135);
  } else if (event.status === "completed") {
    const tokens = event.input_tokens + event.output_tokens;
    const label = event.qa_passed === false ? "待重写" : "已完成";
    const usage = tokens ? " · " + num.format(tokens) + " tokens" : "";
    setStep(step, event.qa_passed === false ? "blocked" : "passed",
      label + " · " + duration(event.elapsed_ms) + usage);
    state.elapsed += event.elapsed_ms;
    state.input += event.input_tokens;
    state.output += event.output_tokens;
    byId("elapsed").textContent = duration(state.elapsed);
    byId("input-tokens").textContent = num.format(state.input);
    byId("output-tokens").textContent = num.format(state.output);
  } else if (event.status === "retry" && event.reason === "qa_rewrite") {
    state.retries++;
    byId("retry-line").dataset.active = "true";
    byId("retry-label").textContent = "质检已退回内容生成 · 第 " + state.retries + " 次重写";
    let afterTarget = false;
    for (const [name, item] of steps) {
      if (name === event.retry_target) afterTarget = true;
      if (afterTarget && item !== step) setStep(item, "idle", "等待重新执行");
    }
  } else if (event.status === "retry") {
    setStep(step, "running", "模型重试中");
    step.title = event.detail;
  } else if (event.status === "failed") {
    setStep(step, "failed", "执行失败");
  }
  updateCount();
}

function empty(container, title, message) {
  const box = element("div", null, "empty");
  box.append(element("strong", title), element("p", message));
  container.replaceChildren(box);
}

function currentFile() {
  return state.tab === "preview" ? state.page + ".md" : reviewFiles[state.tab];
}

function refreshDownload() {
  download.disabled = !state.result?.artifacts[currentFile()];
}

function setTab(tab) {
  state.tab = tab;
  for (const button of tabs) {
    const selected = button.id === "tab-" + tab;
    button.setAttribute("aria-selected", String(selected));
    button.tabIndex = selected ? 0 : -1;
    byId(button.getAttribute("aria-controls")).hidden = !selected;
  }
  if (tab === "gallery") void renderGallery();
  refreshDownload();
}

tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => setTab(tab.id.slice(4)));
  tab.addEventListener("keydown", (event) => {
    const destinations = {
      ArrowLeft: (index - 1 + tabs.length) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    if (!(event.key in destinations)) return;
    event.preventDefault();
    const next = tabs[destinations[event.key]];
    setTab(next.id.slice(4));
    next.focus();
  });
});

download.addEventListener("click", () => {
  const filename = currentFile();
  const text = state.result?.artifacts[filename];
  if (!text) return;
  const type = filename.endsWith(".json") ? "application/json" : "text/markdown;charset=utf-8";
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = element("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
});

function renderPreview() {
  byId("preview-empty").hidden = Boolean(state.result?.qa.passed);
  byId("preview-content").hidden = !state.result?.qa.passed;
  const article = byId("article-preview");
  if (!state.result?.qa.passed) {
    article.replaceChildren();
    return;
  }

  byId("preview-blog").setAttribute("aria-pressed", String(state.page === "blog"));
  byId("preview-pdp").setAttribute("aria-pressed", String(state.page === "pdp"));
  // The server renders this HTML using CommonMark with raw HTML and images disabled.
  article.innerHTML = state.result.preview[state.page];
  for (const link of article.querySelectorAll("a")) {
    if (link.getAttribute("href") === state.result.product.product_path) {
      link.href = "#pane-preview";
      link.addEventListener("click", (event) => {
        event.preventDefault();
        setPage("pdp");
        byId("preview-pdp").focus();
      });
    } else {
      link.removeAttribute("href");
    }
  }
  const last = state.result.qa.checkpoints.at(-1).checks[state.page];
  byId("preview-count").textContent = last.words + " 词 · " + last.faq + " 组 FAQ";
}

function setPage(page) {
  state.page = page;
  renderPreview();
  refreshDownload();
}

byId("preview-blog").addEventListener("click", () => setPage("blog"));
byId("preview-pdp").addEventListener("click", () => setPage("pdp"));

function renderSchema(container, schema) {
  const grid = element("div", null, "result-grid");
  for (const [page, label] of [["blog", "BlogPosting"], ["pdp", "Product"]]) {
    const section = element("section");
    section.append(
      element("h3", label),
      element("p", schema.meta[page].title),
      element("p", schema.meta[page].description),
      element("pre", JSON.stringify(schema.json_ld[page], null, 2), "file-code"),
    );
    grid.append(section);
  }
  container.replaceChildren(grid);
}

function renderTrace(container, trace) {
  const wrapper = element("div", null, "table-wrap");
  wrapper.tabIndex = 0;
  wrapper.setAttribute("aria-label", "事实溯源表");
  const table = element("table", null, "trace-table");
  const head = table.createTHead().insertRow();
  for (const title of ["页面", "产品主张", "来源路径", "精确原值"]) {
    const cell = element("th", title);
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  for (const claim of trace.evidence) {
    const row = body.insertRow();
    row.insertCell().textContent = pageLabels[claim.page];
    row.insertCell().textContent = claim.claim;
    row.insertCell().append(element("code", claim.json_path));
    row.insertCell().append(element("code", JSON.stringify(claim.exact_value)));
  }
  wrapper.append(table);
  container.replaceChildren(wrapper);
}

function renderPolish(container, comparisons) {
  const entries = comparisons.map((item) => {
    const section = element("section", null, "comparison");
    const grid = element("div", null, "diff-grid");
    for (const [label, copy] of [["润色前", item.before], ["润色后", item.after]]) {
      const block = element("div", null, "diff-block");
      const paragraph = element("p", copy);
      paragraph.lang = "en";
      block.append(element("strong", label), paragraph);
      grid.append(block);
    }
    const reason = element("p", item.reason, "hint");
    reason.lang = "en";
    section.append(element("h3", pageLabels[item.page]), grid, reason);
    return section;
  });
  container.replaceChildren(...entries);
}

function renderQA(container, qa) {
  container.replaceChildren(
    element("p", qa.passed ? "质检通过" : "质检未通过", "qa-state" + (qa.passed ? "" : " failed")),
    element("p", "生成 " + qa.attempts + " 次 · " + qa.grounded_claims + " 条已核实主张", "hint"),
  );
  if (qa.untrusted_request_ignored) container.append(element("p", "已隔离不可信请求。", "hint"));
  if (qa.missing_fields.length) {
    container.append(element("p", "缺失字段 · " + qa.missing_fields.join("、"), "hint"));
  }
  for (const entry of qa.checkpoints) {
    const section = element("section", null, "qa-check");
    const stage = entry.stage === "draft" ? "草稿核查" : "润色复检";
    section.append(element("strong", "第 " + entry.attempt + " 次 · " + stage + (entry.passed ? "通过" : "未通过")));
    section.append(element("p",
      "Blog " + entry.checks.blog.words + " 词 · PDP " + entry.checks.pdp.words + " 词", "hint"));
    if (entry.checks.issues.length) {
      const list = element("ul");
      for (const issue of entry.checks.issues) {
        list.append(element("li", issue.location + " · " + issue.detail));
      }
      section.append(list);
    }
    container.append(section);
  }
}

async function renderGallery() {
  const container = byId("pane-gallery");
  try {
    const response = await fetch("/api/gallery");
    if (!response.ok) throw new Error();
    const assets = await response.json();
    if (!assets.length) {
      empty(container, "暂无已归档配图", "成图归档后，可在这里审阅横幅、PDP 主图与版本对比。");
      return;
    }
    const grid = element("div", null, "assets");
    for (const asset of assets) {
      const figure = element("figure");
      const link = element("a");
      const image = element("img");
      image.src = asset.url;
      image.alt = asset.alt || asset.label;
      image.loading = "lazy";
      link.href = asset.url;
      link.target = "_blank";
      link.rel = "noopener";
      link.append(image);
      const caption = element("figcaption");
      caption.append(element("strong", asset.label));
      if (asset.caption) {
        const description = element("p", asset.caption);
        description.lang = "en";
        caption.append(description);
      }
      figure.append(link, caption);
      grid.append(figure);
    }
    container.replaceChildren(grid);
  } catch {
    empty(container, "无法加载配图", "稍后重新打开视觉资产视图。");
  }
}

function renderResult() {
  renderPreview();
  const result = state.result;
  const schema = byId("pane-schema");
  const trace = byId("pane-trace");
  const polish = byId("pane-polish");
  const qa = byId("pane-qa");
  if (result?.qa.passed) {
    renderSchema(schema, JSON.parse(result.artifacts["meta_and_schema.json"]));
    renderTrace(trace, JSON.parse(result.artifacts["fact_trace.json"]));
    renderPolish(polish, result.comparisons);
  } else {
    for (const pane of [schema, trace, polish]) empty(pane, "等待交付文件", "工作流通过质检后显示结果。");
  }
  if (result) renderQA(qa, result.qa);
  else empty(qa, "等待质检结果", "在工作流运行后查看字数、证据和质检记录。");
  byId("result-summary").textContent = result?.qa.passed
    ? result.product.name + " · " + result.qa.grounded_claims + " 条已核实主张"
    : "运行通过后可预览并下载交付文件。";
  refreshDownload();
}

async function readRun(response, animateMock, signal) {
  let buffer = "";
  let finished = false;
  const decoder = new TextDecoder();
  const reader = response.body.getReader();
  for (;;) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const frames = buffer.split("\n\n");
    buffer = frames.pop();
    for (const frame of frames) {
      if (signal.aborted) return;
      const fields = frame.split("\n");
      const type = fields.find((line) => line.startsWith("event: "))?.slice(7);
      const payload = fields.find((line) => line.startsWith("data: "))?.slice(6);
      if (!type || !payload) continue;
      const message = JSON.parse(payload);
      if (type === "node") await onNode(message, animateMock);
      if (type === "run_error") throw new Error(message.message);
      if (type === "result") {
        state.result = message;
        renderResult();
        status(message.qa.passed ? "运行通过" : "质检未通过", message.qa.passed ? "passed" : "failed");
        if (!message.qa.passed) {
          showMessage("本次产物未通过质检。请查看质检报告中的问题与重写记录。");
          setTab("qa");
        }
        finished = true;
      }
    }
    if (done) break;
  }
  if (!finished && !signal.aborted) throw new Error("运行流已断开。请重新运行。");
}

function updateSettings() {
  byId("scenario-detail").textContent = state.examples.get(scenario.value)?.description ?? "";
  byId("mode-detail").textContent = mode.value === "mock" ? "离线模式无需 API 密钥。" : "使用本地配置的模型服务。";
}

scenario.addEventListener("change", updateSettings);
mode.addEventListener("change", updateSettings);
stopButton.addEventListener("click", () => state.run?.abort());
for (const nav of document.querySelectorAll(".nav-link[href^='#']")) {
  nav.addEventListener("click", () => {
    document.querySelector(".nav-link.current")?.classList.remove("current");
    nav.classList.add("current");
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (state.run || !scenario.value) return;
  const mock = mode.value === "mock";
  const payload = { scenario: scenario.value, mock, use_json_word_count: byId("json-words").checked };
  state.run = new AbortController();
  const signal = state.run.signal;
  Object.assign(state, { result: null, page: "blog", elapsed: 0, input: 0, output: 0, retries: 0 });
  setTab("preview");
  renderResult();
  showMessage();
  for (const step of steps.values()) {
    step.removeAttribute("title");
    setStep(step, "idle", "等待执行");
  }
  updateCount();
  byId("retry-line").dataset.active = "false";
  byId("retry-label").textContent = "质检退回重写 · 最多 2 次";
  for (const key of ["elapsed", "input-tokens", "output-tokens"]) byId(key).textContent = "—";
  scenario.disabled = mode.disabled = byId("json-words").disabled = runButton.disabled = true;
  stopButton.hidden = false;
  byId("run-label").textContent = "运行中…";
  status("正在运行", "running");

  try {
    const response = await fetch("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(payload),
      signal,
    });
    if (!response.ok) {
      const body = await response.json();
      throw new Error(typeof body.detail === "string" ? body.detail : "服务无法启动本次运行。");
    }
    await readRun(response, mock && !reducedMotion.matches, signal);
  } catch (error) {
    if (!signal.aborted) {
      status("运行失败", "failed");
      showMessage(error.message);
    }
  } finally {
    if (signal.aborted) {
      status("已停止", "idle");
      for (const step of steps.values()) {
        if (step.dataset.state === "running") setStep(step, "idle", "已停止");
      }
    }
    const restoreFocus = document.activeElement === stopButton;
    state.run = null;
    scenario.disabled = mode.disabled = byId("json-words").disabled = runButton.disabled = false;
    stopButton.hidden = true;
    byId("run-label").textContent = "运行工作流";
    if (restoreFocus) runButton.focus();
  }
});

async function start() {
  renderResult();
  try {
    const response = await fetch("/api/config");
    if (!response.ok) throw new Error();
    const config = await response.json();
    state.examples = new Map(config.examples.map((example) => [example.id, example]));
    scenario.replaceChildren(...config.examples.map((example) => {
      const option = element("option", example.label);
      option.value = example.id;
      return option;
    }));
    mode.querySelector('option[value="live"]').disabled = !config.live_configured;
    scenario.disabled = runButton.disabled = false;
    updateSettings();
  } catch {
    status("配置加载失败", "failed");
    showMessage("无法连接工作台服务。请检查 FastAPI 服务后刷新页面。");
  }
}

void start();
