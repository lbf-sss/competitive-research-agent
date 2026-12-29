"use strict";

const $ = (id) => document.getElementById(id);
const demo = window.workbenchDemo;
const statuses = {documented: "官方文档", limited: "部分证实", unknown: "待验证"};
const dimensions = {input: "输入与首稿", edit: "返工", delivery: "交付", cost: "付费机制"};
let config, current, currentId, drafts, included, selectedSource, busy = false;

function element(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}

async function api(path, options) {
  if (demo) return demo.read(path);
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "请求失败。");
  return data;
}

function notice(message, error = false) {
  $("notice").textContent = message;
  $("notice").hidden = !message;
  $("notice").classList.toggle("error", error);
}

function navigate() {
  const requested = location.hash.slice(1);
  const tab = ["overview", "evidence", "changes"].includes(requested) ? requested : "overview";
  document.querySelectorAll(".view").forEach((view) => { view.hidden = view.id !== tab; });
  document.querySelectorAll("[data-tab]").forEach((link) => {
    if (link.dataset.tab === tab) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

function setOptions(select, options) {
  select.replaceChildren(...options.map(({id, name}) => {
    const option = element("option", name);
    option.value = id;
    return option;
  }));
}

function stat(label, value) {
  const card = element("div", undefined, "metric");
  card.append(element("p", label), element("strong", String(value)));
  return card;
}

function drawMetrics() {
  const {audit} = current;
  $("metrics").replaceChildren(
    stat("资料来源", Object.keys(audit.source_records).length),
    stat("检查项", Object.keys(audit.validated.claims).length),
    stat("复用结论", audit.refresh.reuse.length),
    stat("模型调用", audit.usage_count ?? audit.usage.length)
  );
  $("change-metrics").replaceChildren(
    stat("本轮复核", audit.refresh.refresh.length),
    stat("沿用结论", audit.refresh.reuse.length),
    stat("变更来源", Object.values(audit.refresh.sources).flat().length),
    stat("模型调用", audit.usage_count ?? audit.usage.length)
  );
}

function drawDecision() {
  const {priority, options} = current.audit.validated.decision;
  $("decision-heading").textContent = config.interventions[priority];
  $("decision-text").textContent = options[priority].hypothesis;
  $("decision-signal").textContent = "切换条件 · " + options[priority].switch_if;
}

function sourceAnchor(source, label) {
  const link = element("a", label || source.id + " · " + source.title);
  const url = new URL(source.href);
  if (url.protocol === "https:") link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function showClaim(check, claim) {
  $("claim-title").textContent = check.subject + " · " + (dimensions[check.dimension] || check.dimension);
  $("claim-copy").textContent = claim.text;
  const panel = $("claim-sources");
  panel.replaceChildren();
  if (!claim.citations.length) panel.append(element("p", "此结论仍需验证。"));
  claim.citations.forEach((citation) => {
    const box = element("div", undefined, "source-detail");
    box.append(sourceAnchor(current.audit.source_records[citation.id]), element("p", citation.excerpt));
    panel.append(box);
  });
  $("claim-dialog").showModal();
}

function drawMatrix() {
  const product = $("product-filter").value;
  const rows = config.checks.filter((check) => !product || product === check.subject).map((check) => {
    const claim = current.audit.validated.claims[check.id];
    const row = element("tr");
    const badge = element("span", statuses[claim.status], "badge " + claim.status);
    const statusCell = element("td");
    statusCell.append(badge);
    const button = element("button", claim.text, "claim-button");
    button.type = "button";
    button.addEventListener("click", () => showClaim(check, claim));
    const summary = element("td");
    summary.append(button);
    row.append(element("td", check.subject), element("td", dimensions[check.dimension] || check.dimension), statusCell, summary);
    return row;
  });
  $("matrix").replaceChildren(...rows);
}

function drawChanges() {
  const container = $("change-document");
  container.replaceChildren();
  let list = null;
  for (const line of current.changes.split("\n")) {
    if (!line.trim()) continue;
    const clean = line.replaceAll("**", "");
    if (line.startsWith("# ")) continue;
    if (line.startsWith("- ")) {
      if (!list) {
        list = element("ul");
        container.append(list);
      }
      list.append(element("li", clean.slice(2)));
      continue;
    }
    list = null;
    if (line.startsWith("## ")) container.append(element("h2", clean.slice(3)));
    else container.append(element("p", clean));
  }
}

function drawSources() {
  const buttons = Object.values(drafts).sort((a, b) => a.id.localeCompare(b.id)).map((source) => {
    const button = element("button", source.id + " · " + source.title, "source-button");
    button.type = "button";
    button.setAttribute("aria-pressed", String(source.id === selectedSource));
    button.classList.toggle("excluded", !included.has(source.id));
    button.addEventListener("click", () => { selectedSource = source.id; drawSources(); });
    return button;
  });
  $("sources").replaceChildren(...buttons);
  const source = drafts[selectedSource];
  if (!source) return;
  $("source-title").textContent = source.title;
  const count = config.checks.filter((check) => check.sources.includes(source.id)).length;
  $("source-usage").textContent = source.id + " · 关联 " + count + " 项检查";
  $("source-link").href = sourceAnchor(source).href;
  $("source-note").value = source.body;
  $("source-note").disabled = !included.has(source.id) || busy;
  $("include-source").textContent = included.has(source.id) ? "排除此来源" : "重新纳入";
  $("include-source").disabled = busy || ["S12", "S14"].includes(source.id);
  $("reset-note").disabled = busy;
}

function hasEdits() {
  const baseline = current.audit.source_records;
  const selected = [...included];
  return selected.length !== Object.keys(baseline).length ||
    selected.some((sid) => !baseline[sid] || baseline[sid].body !== drafts[sid].body);
}

async function loadRun(runId) {
  const result = await api("/api/runs/" + encodeURIComponent(runId));
  current = result;
  currentId = runId;
  $("version").value = runId;
  drafts = structuredClone({...config.sources, ...result.audit.source_records});
  included = new Set(Object.keys(result.audit.source_records));
  selectedSource = [...included][0];
  $("download-report").href = demo ? demo.download(runId, "report") : "/download/" + encodeURIComponent(runId) + "/report";
  $("download-changes").href = demo ? demo.download(runId, "changes") : "/download/" + encodeURIComponent(runId) + "/changes";
  drawMetrics();
  drawDecision();
  drawMatrix();
  drawSources();
  drawChanges();
}

async function run() {
  if ($("source-note").value.length > 4000) return;
  busy = true;
  $("run").disabled = true;
  $("version").disabled = true;
  drawSources();
  notice("正在检查资料变动并运行研究流程…");
  try {
    const response = await api("/api/runs", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({previous: currentId, sources: [...included].map((id) => drafts[id])}),
    });
    const job = await waitForJob(response.id);
    if (job.state !== "complete") throw new Error(job.error);
    config = await api("/api/bootstrap");
    setOptions($("version"), config.runs);
    await loadRun(response.id);
    location.hash = "changes";
    notice("增量报告已生成。");
  } catch (error) {
    notice(error.message, true);
  } finally {
    busy = false;
    $("run").disabled = false;
    $("version").disabled = false;
    drawSources();
  }
}

async function waitForJob(id) {
  for (;;) {
    const job = await api("/api/jobs/" + encodeURIComponent(id));
    if (job.state !== "running") return job;
    await new Promise((resolve) => setTimeout(resolve, 750));
  }
}

function enableDemo() {
  for (const id of ["demo-banner", "demo-entry", "demo-controls"]) $(id).hidden = false;
  for (const id of ["run", "editor-actions"]) $(id).hidden = true;
  $("source-note").readOnly = true;
  $("evidence-intro").textContent = "查看所选示例版本使用的资料笔记及其原文链接。";
  setOptions($("scenario"), config.runs.filter(({id}) => id !== "baseline"));
  $("scenario").value = "pricing-update";
  $("replay").addEventListener("click", async () => {
    $("replay").disabled = true;
    try {
      await loadRun($("scenario").value);
      notice("已载入该情景的预生成结果。");
    } catch (error) {
      notice(error.message, true);
    } finally {
      $("replay").disabled = false;
    }
  });
}

async function init() {
  navigate();
  config = await api("/api/bootstrap");
  $("config").textContent = demo ? "公开示例回放" : config.configured ? "DeepSeek 已配置" : "示例与无变更复跑可用";
  if (demo) enableDemo();
  setOptions($("version"), config.runs);
  setOptions($("product-filter"), [{id: "", name: "全部产品"}, ...[...new Set(
    config.checks.map((item) => item.subject)
  )].map((name) => ({id: name, name}))]);
  await loadRun(config.runs[0].id);
  $("version").addEventListener("change", async (event) => {
    if (hasEdits() && !window.confirm("切换版本会丢弃当前未运行的编辑。继续切换？")) {
      event.target.value = currentId;
      return;
    }
    try { await loadRun(event.target.value); notice(""); }
    catch (error) { event.target.value = currentId; notice(error.message, true); }
  });
  $("product-filter").addEventListener("change", drawMatrix);
  $("source-note").addEventListener("input", (event) => { drafts[selectedSource].body = event.target.value; });
  $("reset-note").addEventListener("click", () => {
    const original = current.audit.source_records[selectedSource] || config.sources[selectedSource];
    drafts[selectedSource].body = original.body;
    drawSources();
  });
  $("include-source").addEventListener("click", () => {
    if (included.has(selectedSource)) included.delete(selectedSource);
    else included.add(selectedSource);
    drawSources();
  });
  $("editor").addEventListener("submit", (event) => event.preventDefault());
  $("run").addEventListener("click", run);
}

window.addEventListener("hashchange", navigate);
init().catch((error) => notice(error.message, true));
