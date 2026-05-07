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
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(lastMarkdown);
      } else {
        fallbackCopy(lastMarkdown);
      }
      showToast("markdown 已复制(含内联 SVG)");
    } catch (err) {
      showToast("复制失败:" + err);
    }
  }

  function fallbackCopy(text) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-9999px";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    if (!ok) throw new Error("execCommand copy 返回 false");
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
  const SAMPLE_TEXT = `---
# “总结”功能服务中断事故复盘会议

本次会议围绕 **4月30日至5月1日期间“总结”功能服务中断事故** 展开复盘。会议重点核实了事故影响范围、还原了从任务堆积到服务恢复的时间线,并对事故暴露出的监控告警失效、客服升级机制失灵、业务调度缺乏弹性、服务降级与快速失败策略缺失等问题进行了分析。会议还要求对用户数、任务数、赔偿成本、告警机制、调度策略、快速失败机制及客服侧复盘材料等内容继续补齐和更新。

---

## 事故影响范围与数据核实

会议首先对事故的开始时间、影响用户数、任务量以及任务状态口径进行了反复核对。最初讨论中提到,数据上看 **4月30号晚上21点** 开始出现一些 \`delay\`,但当时尚无用户反馈;到凌晨 **1点** 左右,任务积累数量已开始引发反馈。随后会议明确指出,事故开始时间应以持续积压与超时现象为准,最终将事故开始时间确定为 **4月30号晚上21点**,并认为此后持续存在超时与积压。

对于判断标准,会议特别强调 **不能仅看 429**,因为出现 429 并不一定必然对进程产生影响。实际排查中更关注的是 **delay 大于 spend** 的情况,包括以 **60s** 等阈值进行观察。同时,任务超时阈值被明确为 **20 min**,会议要求进一步查看是否存在超过 **20 min** 的任务。

数据来源方面,会议提到数据库中的 \`splits\` 记录为 **04113**,即本次排查所指向的数据。研发侧还通过数据库发现:从 **下午两点** 起曾出现过一波任务异常,但数量不多,并且随后被消费掉;到 **晚上21点** 又出现一波新的任务堆积。对此,会议指出,如果研发无法给出准确时间,会显得不专业,因为任务成功与失败状态理应明确。

关于任务量,会议记录显示:**113 的任务数量在4月30号和5月1号两天一共有14万**。同时提到查询的是“英考表”,其标识为 **C 开头**,即 **C 113**。关于用户数,最初有 **1249用户** 的说法,但会议随即澄清,**1249是客诉用户数**,并不能代表实际受影响用户数。后续重新查询后,得到的数据是:当时出仓查询显示有 **35000个用户**,对应 **14万个任务**。会议明确要求将真实用户数 **35000** 和对应任务数 **14万** 直接更新到文档中,并强调不要取整,事故分析必须尽量准确。

客诉数据方面,会议提到 **5月1号10:29 a.m. 客服宣布了**。客服侧数据中还出现 **30号389人、5月1号65人** 的记录。但会议强调,客诉数量并不是核心,核心是最终实际影响了多少用户;不可能只有客诉用户受到影响,只是这些用户通过客诉渠道反馈了问题。因此,所有已有数据都应在文档中说明清楚。

会议还提到,客诉中包含一些可能与本次事故不完全一致的问题。例如,有些任务一直处于“生成中”,但状态等于 \`fail\`,按逻辑应直接是失败;另有一个客诉表现为前端通过 \`get detail\` 接口返回的 \`data id\` 是同一个,但同一个任务出现两种状态。会议认为,客诉中可能混有非本次事故的问题,但这并不影响必须补齐真实影响用户数与任务数。

在后续核查中,会议发现 **5月2号还有37个失败的**,并且 **113 的任务数量一直在增加**,当前仍有一些失败任务。排查人员提到,查询 **30号和1号** 的数据时,数量一直变化,从 **233** 到 **243**,再到 **255**,现在是 **260**。会议讨论后发现,部分任务可能仍处于“生成中”,未被标记为 \`-113\`,而是在用户触发前端查询后才逐渐转成 \`-113\`。进一步确认的原因是:**只有用户在前端操作查询时,\`task status\` 字段才会被标记为 \`-113\`;否则会一直保持为 \`0\`**。这也解释了为什么 \`-113\` 的任务数会持续上涨。

针对仍处于 \`0\` 状态的任务,会议中先提到当前还有 **2000多任务状态是0**,随后又查到 **3000多**,合计为 **3114个任务状态是0**。会议认为,对于 **4月30号21点到5月1号3点** 这一时间段内的任务,这 **3000多** 大概率也属于失败任务,要求将其纳入事故影响范围,并更新用户数和任务数。

赔偿与补偿方面,会议记录显示:赔偿中有一个阅读会员,总共是 **115320 min**;另有 **192个600 min的小时包,10小时**。会议要求继续确认这些补偿究竟是“小时包”还是“10小时包”,并核算到金额,包括小时包和月度会员等成本。

---

## 事故时间线与处理过程复盘

事故的时间线在会议中被较为清晰地还原。根据讨论,事故从 **4月30日晚上21点** 开始出现 \`delay\` 和持续积压,但当时没有任何告警触发,也没有及时被人工升级。问题真正暴露出来,是在次日 **5月1日早上8:21**,由 **高雪** 在群里反馈问题后才被发现。会议明确指出,这次不是通过告警发现,而是通过人工反馈暴露出来。

问题暴露后,相关负责人立即通过电话联系相关人员启动处理流程,涉及人员包括 **李建、赵铎、PPP、梁祝、校友** 等。会议认为,从问题暴露后的响应来看,后续处理整体是及时的。

初步排查后,研发开始调整调度策略。会议中提到“从4月9号开始调整调度策略”,但上下文显示该处被认为应为 **5月1号**。最初的方案是 **调低 GB 达的比例**。不过,随后发现任务堆积过多,仅通过调低比例无法解决问题,必须通过增加服务器节点来缓解压力。

扩容操作发生在 **5月1日9:50**。会议确认,当时由 **亮亮** 上线操作,为服务器增加了 **3个节点**,从原有的 **6个** 增加到 **9个**。扩容后,从 **9:50** 开始手动清除历史堆积任务。最终,整个服务在 **5月1日10:12** 恢复正常。

会议对处理效率作出评价:从 **8:21** 问题暴露,到 **10:12** 服务恢复,总耗时不到两小时。虽然中间经历了策略调整和扩容,但整体处理过程被认为是及时且可以接受的。

然而,会议也强调,本次事故最严重的问题在于:从 **4月30日21点** 问题开始,到次日早上被人工发现,持续了十几个小时没有任何告警。同时,客服侧在凌晨 **1点** 已有内部讨论,但问题未按既定流程升级,导致事故未能更早暴露。

---

## 根本原因分析与责任归属

会议将本次事故的直接原因指向 **429**。相关讨论中明确提到:“问题的本质就是有结原因,就是429”,“直接原因是这边的429”。同时,会议中还提到后台监控曾显示从 **两点** 开始有一波 **40%~50%** 的波动,随后在 **三点** 时有所下降。另有表述提到“百兰60% 蒸吐机压”,但该表达来自语音转写,会议中未进一步展开解释。

更深层的问题,被归纳为三个方面。

第一,**监控告警机制缺失或失效**。会议多次强调,核心问题不是故障本身,而是故障没有被监控出来、没有被及时抛出来。原本 Summary 服务已有两个告警:一个是 **超出10 min的任务数**,另一个是 **队列当前积压数量**。但由于数据库迁移,原先数据源为 **MySQL**,后迁移到 **TiDB**,告警脚本或元数据未同步更新,导致告警没有触发。会议认为,这一问题在 **四月份** 已经存在。另一个错误数告警初步判断可能是 **UIO** 问题:\`HTTPS\` 可以报出来,但 \`HTTP\` 脚本不行。会议要求在文档中把“为什么之前 Summary 的两个告警没有告出来”写清楚,尤其要明确是 **数据迁移导致告警脚本未更新**,并写明问题发生时间。

第二,**CSC 客服侧升级机制失效**。会议指出,售后客服的升级完全失效,是本次事故的主要问题之一。客服侧在凌晨已有内部讨论,但没有按照流程进行升级。会议认为,既然此前已经建立过问题升级流程,并且在转写等场景中曾经生效,那么此次在总结业务上失效,需要追责。会议要求后续确认客服侧责任人,并将客服侧复盘文档附入总文档。

第三,**业务系统缺少服务降级、熔断与快速失败策略**。会议认为,业务调度缺乏弹性是深层原因之一。面对上游服务异常、模型侧 429 或大量不可用模型时,系统没有足够智能的动态分发与降级能力,导致任务持续堆积,问题被放大。会议明确提出,服务降级策略缺失是本次事故的第三个核心问题。

此外,会议还提到服务升级和数据迁移后的检查机制不足。数据库迁移或服务升级完成后,应对相关监控、数据源、脚本以及上下游依赖进行系统性梳理,而不是仅完成迁移本身。

---

## 修复措施与长期改进计划

会议围绕本次事故暴露的问题,讨论了监控告警、业务调度、快速失败、服务降级、上下游联动、自动扩缩容和全链路治理等改进方向。

在监控告警方面,会议明确指出现有机制不完善。此前 Summary 服务虽然存在两个告警:**超出10分钟的任务数** 和 **队列当前积压数量**,但由于数据源迁移后脚本未更新,导致实际未能发挥作用。会议要求补充监控告警策略、on call 机制和应急流程的相关内容,并将监控告警与应急流程文档附入事故复盘文档。会议还提到电话报警功能尚未测试好,因此需要确认电话报警是否已测试完成,再写入对应时间。

在业务调度方面,会议提到动态调度分发的技术方案此前已经写过文档,但一直排期未做。此前曾由校委临时加过一个方案,通过固定比例并按小时动态调整比例来解决峰值问题,但会议认为该方案解决得不彻底,需要更精确的分发机制。最终方向应是根据模型调用反馈的错误码进行动态调整,例如在发现 429 后,将流量打到其他节点或其他模型,而不是继续硬打不可用模型。

会议还指出,调度策略不应只针对某一个模型或某一路径,而应面向所有模型。当某模型出现失败、429 或不可用时,系统应具备降级和动态路由能力。实际处理中,最终也是通过调低 \`jumbl net\` 比例来解决问题。会议要求将业务调度策略用更易懂的语言重新写清楚,并补充方案、时间和负责人。

在快速失败与服务降级方面,会议认为 Summary 服务位于总结链路的下游,如果上游 ASR 或转写出现故障,可能导致大量任务涌入 Summary 服务,从而拖垮下游。系统应具备快速失败能力,避免任务长期堆积;也应具备熔断或流量削减能力,例如在部分服务不可用时,可以掐掉一部分流量,保证剩余任务继续运行,避免整体崩溃。会议中举例提到,可以考虑类似“掐掉10%的流量,保证90%的任务运行”的容断思路。

在上下游联动方面,会议强调,上游扩容或出现异常时,应主动拉群通知下游,使下游提前准备承接流量,避免洪峰直接冲击下游接口。会议认为,上下游联动非常重要,不能出现上游任务量特别大、下游接口能力特别小的情况。

在扩缩容机制方面,会议指出 Summary 服务目前扩缩容是 **手动操作**,并非自动扩缩容。会议认为,自动扩缩容机制不应只基于 CPU 使用率,还应考虑队列堆积程度等业务指标。同时,也需要从业务层面对任务数量做一定限定,例如达到某个任务量级就扩容到相应规模,并设置上限。

会议还讨论到模型侧瓶颈。由于本次问题表现为模型侧出现 429,中间环节无法根本解决模型能力不足的问题,因此仍需解决模型侧瓶颈。如果瓶颈在相关模型服务侧,则需要通过增加资源或其他方式解决。会议还提到此前已购买不少 PT,虽然现在无法应对高峰期,但平时多数时间空闲,存在资源浪费问题。

最后,会议提出应进行举一反三:转写业务也可能需要自查快速失败和降级策略;各业务系统的应用层监控告警也可能存在缺失;每个业务团队都应梳理一遍各自的应用层告警。会议要求将下方详细分析单独整理成文件,并在复盘文档中列出链接。

---

## Action Items

**@Speaker 2**

- [ ] 核算赔偿和补偿成本,包括小时包数量、月度会员数量,并折算到金额 - [TBD]
- [ ] 将小时包数量和月度会员数量更新到文档中,使补偿信息更易理解 - [TBD]
- [ ] 确认补偿中的小时包是否为 **600分钟、10个小时**,并在文档中明确口径 - [TBD]
- [ ] 补充监控告警策略相关信息,说明现有告警项、缺失原因及修复方向 - [TBD]
- [ ] 补充 on call 机制相关信息,说明机制是否已发布、为何未执行及后续改进方式 - [TBD]
- [ ] 补充应急流程相关信息,并将应急流程文档附入事故复盘文档 - [TBD]
- [ ] 向客服侧询问复盘文档,将客服侧复盘文档附入总文档,并明确客服侧责任人 - [TBD]
- [ ] 查看老板们的日历,确定正式复盘会议时间 - [TBD]

**@Speaker 3**

- [ ] 查看是否存在超过 **20 min** 的任务,并用于确认超时影响范围 - [TBD]
- [ ] 将真实受影响用户数 **35000** 和对应任务数 **14万** 直接更新到文档中,不做取整处理 - [TBD]
- [ ] 再次跑数确认受影响用户数和任务数,确保口径准确 - [TBD]
- [ ] 将 **3114个状态为0** 且位于 **4月30号21点到5月1号3点** 时间段内、大概率失败的任务纳入事故影响范围,并更新用户数和任务数 - [TBD]
- [ ] 询问并补充开发成本、赔偿成本和补偿成本 - [TBD]
- [ ] 确认补偿项究竟是小时包还是10小时包,并统一文档口径 - [TBD]
- [ ] 在文档中写清楚为什么之前 Summary 的两个告警没有触发,尤其说明数据迁移导致告警脚本未更新的原因 - [TBD]
- [ ] 在文档中明确监控告警缺失的原因和问题发生时间 - [TBD]
- [ ] 将告警策略、业务调度策略和快速失败策略用通俗清晰的语言写明,并补充时间和负责人 - [TBD]
- [ ] 补全服务降级策略相关内容,说明面对模型不可用、429、大量任务堆积时的处理方式 - [TBD]
- [ ] 将详细分析内容单独整理为文件,并在事故复盘文档中列出链接 - [TBD]
- [ ] 回头完善复盘文档,对不准确、不清楚或 AI 生成不通顺的语句进行调整 - [TBD]
- [ ] 尽快编辑文档中需要修改和完善的部分,提升文档可读性和准确性 - [TBD]

**@Speaker 5**

- [ ] 重新查询并过滤所有非总结任务类型,例如转写、润色等,确保影响范围只覆盖本次“总结”事故相关任务 - [TBD]
- [ ] 确认并更新受影响用户数和任务数,统一最终统计口径 - [TBD]
- [ ] 针对业务调度部分,补充完整方案,并写清楚实施时间 - [TBD]
- [ ] 重新编写业务调度策略,用清晰易懂的语言说明动态分发、模型反馈错误码处理、429后路由调整等机制,并补充时间和负责人 - [TBD]
- [ ] 重新编写快速失败策略,说明触发条件、失败标记、任务终止逻辑、用户侧表现,并补充时间和负责人 - [TBD]
- [ ] 确认电话报警功能是否已经测试完成,并在文档中更新对应时间 - [TBD]

**@Speaker 6**

- [ ] 整理一份 Summary 后端故障告警排查文档,以便后续遇到类似问题时提升处理效率 - [TBD]
- [ ] 将监控告警和应急流程相关文档附入事故复盘文档 - [TBD]
`;
})();
