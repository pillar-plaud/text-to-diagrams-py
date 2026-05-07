/* text-to-diagrams Web UI 前端逻辑
 *
 * 设计要点:
 * - 不依赖任何打包器 / 框架,纯原生 DOM API
 * - markdown-it 通过 <script defer> 在 head 里引入,本文件也 defer,
 *   所以执行时 DOM ready 且 markdownit 已挂在 window 上。
 * - SVG 已经被后端内联到 markdown 里,前端开 html: true 直接渲染。
 */

(function () {
  "use strict";

  const $ = (sel) => document.querySelector(sel);

  const els = {
    input: $("#input"),
    preview: $("#preview"),
    btnGenerate: $("#btn-generate"),
    btnSample: $("#btn-sample"),
    btnClear: $("#btn-clear"),
    btnCopyMd: $("#btn-copy-md"),
    metaStatus: $("#meta-status"),
    charCount: $("#char-count"),
    stats: $("#stats"),
    toast: $("#toast"),
    modeSwitch: document.querySelector(".mode-switch"),
  };

  let lastMarkdown = "";
  let inFlight = false;
  let toastTimer = null;
  // mode 持久化到 localStorage,刷新保留用户选择
  let currentMode = (() => {
    const v = localStorage.getItem("t2d-mode");
    return v === "summary" || v === "both" ? v : "diagrams";
  })();

  const md = window.markdownit({
    html: true,        // 关键:让 <svg> 块原样输出
    linkify: true,
    breaks: false,
    typographer: false,
  });

  // ---------- 工具 ----------

  function fmtNum(n) {
    if (typeof n !== "number") return "—";
    return n.toLocaleString("en-US");
  }

  function showToast(msg, durationMs = 2200) {
    els.toast.textContent = msg;
    els.toast.classList.add("show");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("show"), durationMs);
  }

  function setBusy(busy, label) {
    inFlight = busy;
    els.btnGenerate.disabled = busy;
    els.btnGenerate.dataset.loading = busy ? "true" : "false";
    els.btnGenerate.textContent = busy ? (label || "生成中…") : "生成图";
    els.input.readOnly = busy;
  }

  function updateCharCount() {
    els.charCount.textContent = String(els.input.value.length);
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function renderEmpty() {
    els.preview.innerHTML =
      '<div class="preview-empty">' +
      "<p>右侧将显示生成结果(原文 + 自动插入的图)。</p>" +
      '<p class="hint">SVG 直接内联到页面,不写盘也不缓存,刷新即清空。</p>' +
      "</div>";
    els.stats.textContent = "";
    els.btnCopyMd.disabled = true;
    lastMarkdown = "";
  }

  function renderLoading() {
    els.preview.classList.add("is-loading");
    els.preview.innerHTML =
      '<div class="loading">' +
      '<div class="loading-spinner" aria-hidden="true"></div>' +
      '<div class="loading-text">正在规划与渲染…</div>' +
      '<div class="loading-sub">通常 30s ~ 90s</div>' +
      "</div>";
    els.stats.textContent = "正在生成…";
  }

  function renderError(title, detail) {
    els.preview.classList.remove("is-loading");
    els.preview.innerHTML = "";
    const block = document.createElement("div");
    block.className = "error-block";
    const t = document.createElement("div");
    t.className = "error-title";
    t.textContent = title;
    const d = document.createElement("pre");
    d.className = "error-detail";
    d.textContent = detail;
    block.append(t, d);
    els.preview.append(block);
    els.stats.textContent = "";
    els.btnCopyMd.disabled = true;
  }

  // 把一段 standalone HTML 装进 srcdoc iframe,并按内容高度自适应
  function makeSummaryFrame(html) {
    const frame = document.createElement("iframe");
    frame.className = "summary-frame";
    // sandbox 允许同源(以便我们读 contentDocument 调高度),但禁脚本/表单
    frame.setAttribute("sandbox", "allow-same-origin");
    frame.setAttribute("title", "总结图");
    frame.style.height = "400px"; // 占位,下面会改
    frame.srcdoc = html;
    frame.addEventListener("load", () => {
      try {
        const doc = frame.contentDocument;
        if (!doc) return;
        const h = Math.max(
          doc.documentElement.scrollHeight,
          doc.body.scrollHeight
        );
        // 加 4px 防止滚动条
        frame.style.height = h + 4 + "px";
      } catch (_) {
        /* cross-origin 报错就保持默认 */
      }
    });
    return frame;
  }

  function renderResult(data) {
    els.preview.classList.remove("is-loading");
    const mode = data.mode || "diagrams";
    lastMarkdown = data.markdown || "";

    els.preview.innerHTML = "";

    // 单图失败提示(顶部红框)
    if (Array.isArray(data.errors) && data.errors.length) {
      const wrap = document.createElement("div");
      wrap.className = "error-block";
      const title = document.createElement("div");
      title.className = "error-title";
      title.textContent = `部分图渲染失败(${data.errors.length} 张)— 已在原位置留 HTML 注释`;
      const detail = document.createElement("pre");
      detail.className = "error-detail";
      detail.textContent = data.errors
        .map((e) => `#${e.figure_idx} ${e.diagram_type}: ${e.error}`)
        .join("\n");
      wrap.append(title, detail);
      els.preview.append(wrap);
    }

    // 总结图(both 模式时放在最上面,先看结论)
    if (mode === "summary" || mode === "both") {
      const section = document.createElement("section");
      section.className = "dual-section";
      if (mode === "both") {
        const title = document.createElement("div");
        title.className = "dual-section-title";
        title.textContent = "总结图 · 一图看完";
        section.append(title);
      }
      if (data.summary_skipped) {
        const note = document.createElement("div");
        note.className = "summary-skip";
        const reason = data.summary_skip_reason || "文本不含明确结论";
        note.innerHTML =
          `<strong>已跳过总结图。</strong> ${escapeHtml(reason)}` +
          (mode === "both" ? "" : "(可改回 <em>分点配图</em> 模式继续)");
        section.append(note);
      } else if (data.summary_html) {
        section.append(makeSummaryFrame(data.summary_html));
      }
      els.preview.append(section);
    }

    // 分点配图(both 模式时排在总结图下)
    if (mode === "diagrams" || mode === "both") {
      const section = document.createElement("section");
      section.className = "dual-section";
      if (mode === "both") {
        const title = document.createElement("div");
        title.className = "dual-section-title";
        title.textContent = "分点配图 · 原文 + 内联 SVG";
        section.append(title);
      }
      const md_root = document.createElement("div");
      md_root.innerHTML = md.render(lastMarkdown);
      section.append(md_root);
      els.preview.append(section);
    }

    // 状态栏
    const u = data.usage || {};
    const dCount = (data.plan && data.plan.diagrams && data.plan.diagrams.length) || 0;
    const summaryFlag = (mode === "summary" || mode === "both")
      ? `<span>${data.summary_skipped ? "总结图 跳过" : "总结图 ✓"}</span>` : "";
    els.stats.innerHTML =
      `<span>模式 <strong>${mode}</strong></span>` +
      (mode !== "summary" ? `<span><strong>${dCount}</strong> 张图</span>` : "") +
      summaryFlag +
      `<span>tokens <strong>${fmtNum(u.total_tokens)}</strong> ` +
      `(prompt ${fmtNum(u.prompt_tokens)}, completion ${fmtNum(u.completion_tokens)}, ` +
      `cached ${fmtNum(u.cached_prompt_tokens)})</span>` +
      `<span>${(data.duration_seconds || 0).toFixed(1)}s</span>`;

    // 复制 markdown 仅在有 markdown 时启用(diagrams / both)
    els.btnCopyMd.disabled = !lastMarkdown;
  }

  // ---------- 主流程 ----------

  async function handleGenerate() {
    if (inFlight) return;
    const text = els.input.value.trim();
    if (!text) {
      showToast("请先输入 markdown 文本");
      els.input.focus();
      return;
    }

    setBusy(true);
    renderLoading();
    els.metaStatus.textContent = "正在调用 LLM…";

    let resp;
    try {
      resp = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, mode: currentMode }),
      });
    } catch (err) {
      setBusy(false);
      els.metaStatus.textContent = "网络错误";
      renderError("网络错误", String(err));
      return;
    }

    let payload = null;
    try {
      payload = await resp.json();
    } catch (_) {
      /* leave null */
    }

    if (!resp.ok) {
      setBusy(false);
      els.metaStatus.textContent = `失败(${resp.status})`;
      const detail =
        (payload && (payload.detail || payload.message)) ||
        `HTTP ${resp.status} ${resp.statusText}`;
      renderError(`生成失败 · HTTP ${resp.status}`, detail);
      return;
    }

    setBusy(false);
    els.metaStatus.textContent = "生成完成";
    renderResult(payload);
  }

  async function copyMarkdown() {
    if (!lastMarkdown) return;
    try {
      await navigator.clipboard.writeText(lastMarkdown);
      showToast("markdown 已复制(含内联 SVG)");
    } catch (err) {
      showToast("复制失败:" + err);
    }
  }

  function loadSample() {
    els.input.value = SAMPLE_TEXT;
    updateCharCount();
    els.input.focus();
  }

  function clearInput() {
    if (!els.input.value) return;
    els.input.value = "";
    updateCharCount();
    renderEmpty();
    els.metaStatus.textContent = "已清空";
    els.input.focus();
  }

  // ---------- 事件绑定 ----------

  els.btnGenerate.addEventListener("click", handleGenerate);
  els.btnSample.addEventListener("click", loadSample);
  els.btnClear.addEventListener("click", clearInput);
  els.btnCopyMd.addEventListener("click", copyMarkdown);
  els.input.addEventListener("input", updateCharCount);

  // 模式切换
  function applyModeUI() {
    if (!els.modeSwitch) return;
    els.modeSwitch.querySelectorAll(".mode-opt").forEach((b) => {
      b.classList.toggle("is-on", b.dataset.mode === currentMode);
    });
  }
  if (els.modeSwitch) {
    els.modeSwitch.addEventListener("click", (e) => {
      const btn = e.target.closest(".mode-opt");
      if (!btn) return;
      const m = btn.dataset.mode;
      if (m && m !== currentMode) {
        currentMode = m;
        localStorage.setItem("t2d-mode", m);
        applyModeUI();
      }
    });
  }
  applyModeUI();

  // Cmd/Ctrl + Enter 触发生成
  els.input.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      handleGenerate();
    }
  });

  // ---------- init ----------
  updateCharCount();

  // ---------- 示例文本 ----------
  const SAMPLE_TEXT = `# 客服 AI 接入新流程的可观测性方案

## 背景

去年 Q4 上线的客服 AI 平均处理 1.2 万次咨询/天,占客服总量的 38%。
但工单回流率从 6% 升到 11%,主要原因是模型答错被升级到人工。我们决定
铺一套从输入侧到反馈侧的全链路可观测性。

## 数据采集层

请求进入网关后,先打 trace_id,然后分三路采集:
1. 输入文本入 ClickHouse,带 user_id、session_id、入口 channel。
2. 模型调用日志(prompt + completion + token usage)入 Loki。
3. 客服评价 + 回流工单入 Postgres,按 trace_id 关联。

## 指标体系

我们盯三类核心指标:
- 准确率代理指标:用户连续追问次数 / 用户主动结束率
- 成本指标:每问平均 token、被命中的 cache 比例
- 体验指标:p50/p95 响应时延、首 token 延迟

## 上线节奏

- 第 1 周:埋点 + ClickHouse 落表
- 第 2 周:核心 dashboard,接 oncall 告警
- 第 3 周:用户主动评价入闭环,回流工单 trace 串联
- 第 4 周:复盘,确认是否切第二期(自动化反馈训练)
`;
})();
