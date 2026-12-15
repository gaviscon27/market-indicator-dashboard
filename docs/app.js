(() => {
  "use strict";

  const STORAGE_KEYS = {
    theme: "mid_theme",
    font: "mid_font",
    vaultName: "mid_vault_name",
    vaultFolder: "mid_vault_folder",
    imageMode: "mid_image_mode",
    ghRepo: "mid_gh_repo",
    ghBranch: "mid_gh_branch",
    ghPat: "mid_gh_pat",
    memoPrefix: "mid_memo_",
  };

  const state = {
    manifest: null,
    dates: [],
    currentDate: null,
    snapshot: null,
    activeSection: "all",
    chartView: "png", // "png" | "interactive"
    chartGroup: "all",
    fontSteps: ["sm", "md", "lg"],
  };

  const $ = (id) => document.getElementById(id);

  function showToast(msg, ms = 2600) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => el.classList.add("hidden"), ms);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderInlineMd(text) {
    return escapeHtml(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  function formatNumber(val, decimals = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "-";
    return Number(val).toLocaleString("ko-KR", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function formatUkValue(val) {
    const n = Number(val || 0);
    if (Math.abs(n) >= 10000) {
      const jo = n / 10000;
      return `${jo > 0 ? "+" : ""}${jo.toFixed(1)}조원`;
    }
    const uk = Math.round(n);
    return `${uk > 0 ? "+" : ""}${uk.toLocaleString("ko-KR")}억원`;
  }

  function valSignClass(val) {
    const n = Number(val || 0);
    if (n > 0) return "val-up";
    if (n < 0) return "val-down";
    return "val-flat";
  }

  function deltaBadgeClass(val) {
    const n = Number(val || 0);
    if (n > 0) return "up";
    if (n < 0) return "down";
    return "flat";
  }

  function getPublicBaseUrl() {
    if (state.manifest?.public_base_url) {
      return state.manifest.public_base_url.replace(/\/$/, "");
    }
    const { origin, pathname } = window.location;
    if (origin && origin.startsWith("http")) {
      const dir = pathname.endsWith("/") ? pathname : pathname.replace(/\/[^/]*$/, "/");
      return `${origin}${dir}`.replace(/\/$/, "");
    }
    return "";
  }

  function inferRepoFromPagesUrl() {
    const host = window.location.hostname || "";
    const pathParts = window.location.pathname.split("/").filter(Boolean);
    if (host.endsWith(".github.io") && pathParts.length >= 1) {
      const owner = host.replace(/\.github\.io$/, "");
      return `${owner}/${pathParts[0]}`;
    }
    return "";
  }

  /* ---------------- Theme & Font ---------------- */
  function initPreferences() {
    const savedTheme = localStorage.getItem(STORAGE_KEYS.theme) || "dark";
    applyTheme(savedTheme);

    const savedFont = localStorage.getItem(STORAGE_KEYS.font) || "md";
    document.documentElement.dataset.font = savedFont;

    $("inputVaultName").value = localStorage.getItem(STORAGE_KEYS.vaultName) || "Obsidian Vault";
    $("inputVaultFolder").value = localStorage.getItem(STORAGE_KEYS.vaultFolder) || "지표노트";
    $("selectImageMode").value = localStorage.getItem(STORAGE_KEYS.imageMode) || "remote";

    const inferred = inferRepoFromPagesUrl();
    $("inputRepo").value = localStorage.getItem(STORAGE_KEYS.ghRepo) || inferred;
    $("inputBranch").value = localStorage.getItem(STORAGE_KEYS.ghBranch) || "main";
    $("inputPat").value = localStorage.getItem(STORAGE_KEYS.ghPat) || "";
    updateActionsDirectLink();
  }

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem(STORAGE_KEYS.theme, theme);
    $("btnTheme").textContent = theme === "dark" ? "☀️" : "🌙";
    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) metaTheme.content = theme === "dark" ? "#0d1117" : "#f3f6fb";
  }

  function cycleFontSize() {
    const cur = document.documentElement.dataset.font || "md";
    const next = state.fontSteps[(state.fontSteps.indexOf(cur) + 1) % state.fontSteps.length];
    document.documentElement.dataset.font = next;
    localStorage.setItem(STORAGE_KEYS.font, next);
    const labelMap = { sm: "작게", md: "보통", lg: "크게" };
    showToast(`글자 크기: ${labelMap[next]}`);
  }

  /* ---------------- Data Loading ---------------- */
  async function loadManifest() {
    try {
      const resp = await fetch(`./data/manifest.json?t=${Date.now()}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const manifest = await resp.json();
      state.manifest = manifest;
      state.dates = manifest.dates || [];

      if (!state.dates.length) {
        $("loadingState").innerHTML =
          "<p>아직 생성된 지표 데이터가 없습니다.<br/>파이프라인(<code>python -m src.pipeline run</code>)을 먼저 실행해 주세요.</p>";
        $("statusMeta").textContent = "데이터 없음";
        return;
      }

      populateDateSelect();
      await loadDate(manifest.latest || state.dates[0]);
    } catch (err) {
      $("loadingState").innerHTML = `<p>데이터를 불러오지 못했습니다.<br/><small>${escapeHtml(err.message)}</small></p>`;
      $("statusMeta").textContent = "로드 오류";
    }
  }

  function populateDateSelect() {
    const sel = $("dateSelect");
    sel.innerHTML = "";
    state.dates.forEach((d) => {
      const opt = document.createElement("option");
      opt.value = d;
      opt.textContent = d;
      sel.appendChild(opt);
    });
  }

  function updateDateNavButtons() {
    const idx = state.dates.indexOf(state.currentDate);
    // dates are descending (latest = index 0)
    $("btnNextDate").disabled = idx <= 0;
    $("btnPrevDate").disabled = idx < 0 || idx >= state.dates.length - 1;
    $("dateSelect").value = state.currentDate || "";
  }

  async function loadDate(dateStr) {
    state.currentDate = dateStr;
    updateDateNavButtons();
    $("loadingState").classList.remove("hidden");

    try {
      const resp = await fetch(`./data/${dateStr}.json?t=${Date.now()}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.snapshot = await resp.json();
      $("loadingState").classList.add("hidden");
      renderAll();
    } catch (err) {
      $("loadingState").innerHTML = `<p>${dateStr} 리포트를 불러오지 못했습니다. (${escapeHtml(err.message)})</p>`;
    }
  }

  /* ---------------- Rendering ---------------- */
  function renderAll() {
    const snap = state.snapshot;
    if (!snap) return;

    const invDate = snap.investor?.business_date || snap.date;
    $("statusMeta").textContent = `기준일 ${snap.date} · 수급 ${invDate} · ${snap.updated_at || ""}`;
    $("summaryDateBadge").textContent = `기준일 ${snap.date}`;

    renderInvestorSummary(snap.investor);
    renderIndicatorSummary(snap.indicators || []);
    renderCharts(snap);
    renderCalendar(snap.calendar);
    loadMemoForDate(snap.date);
    applySectionVisibility();
  }

  function applySectionVisibility() {
    const panels = document.querySelectorAll("[data-section-panel]");
    panels.forEach((panel) => {
      const sec = panel.dataset.sectionPanel;
      const show = state.activeSection === "all" || state.activeSection === sec;
      panel.classList.toggle("hidden", !show);
    });
    if (state.chartView === "interactive") {
      requestAnimationFrame(() => drawAllInteractiveCanvases());
    }
  }

  function renderInvestorSummary(inv) {
    const wrap = $("investorSummaryCard");
    if (!inv || !inv.available) {
      wrap.innerHTML = `
        <div class="inv-header">
          <div class="inv-title">🏦 Kospi 주체별 순매수</div>
          <span class="inv-pill">데이터 없음</span>
        </div>
        <p class="section-sub">${escapeHtml(inv?.status_note || "코스피 수급 CSV 데이터가 없습니다.")}</p>
      `;
      return;
    }

    const lat = inv.latest || {};
    const cum = inv.cumulative_18m || {};
    wrap.innerHTML = `
      <div class="inv-header">
        <div class="inv-title">
          🏦 Kospi 주체별 순매수
          <span class="inv-pill">${escapeHtml(inv.business_date)} 영업일 기준</span>
        </div>
        <span class="inv-pill">${escapeHtml(inv.foreign_ma4_signal || "18개월 누적")}</span>
      </div>
      <div class="inv-grid">
        <div class="inv-cell">
          <div class="inv-label">외국인 (당일)</div>
          <div class="inv-val ${valSignClass(lat.foreign)}">${escapeHtml(lat.foreign_label || "-")}</div>
          <div class="inv-sub">18M 누적 ${escapeHtml(cum.foreign_label || "-")}</div>
        </div>
        <div class="inv-cell">
          <div class="inv-label">기관 (당일)</div>
          <div class="inv-val ${valSignClass(lat.inst)}">${escapeHtml(lat.inst_label || "-")}</div>
          <div class="inv-sub">18M 누적 ${escapeHtml(cum.inst_label || "-")}</div>
        </div>
        <div class="inv-cell">
          <div class="inv-label">개인 (당일)</div>
          <div class="inv-val ${valSignClass(lat.indiv)}">${escapeHtml(lat.indiv_label || "-")}</div>
          <div class="inv-sub">18M 누적 ${escapeHtml(cum.indiv_label || "-")}</div>
        </div>
        <div class="inv-cell">
          <div class="inv-label">연기금 (당일)</div>
          <div class="inv-val ${valSignClass(lat.pension)}">${escapeHtml(lat.pension_label || "-")}</div>
          <div class="inv-sub">전일 외인 ${escapeHtml(lat.foreign_prev_label || "-")}</div>
        </div>
      </div>
    `;
  }

  function renderIndicatorSummary(indicators) {
    const container = $("indicatorGroups");
    const groups = [
      { key: "kr", label: "🇰🇷 국내 지수 (20 · 60일선)" },
      { key: "us", label: "🇺🇸 미국 지수 (50 · 100일선)" },
      { key: "macro", label: "🌐 환율 · 금리 · 원자재" },
      { key: "sentiment", label: "😱 공포탐욕 · 변동성 (VIX)" },
    ];

    container.innerHTML = groups
      .map((g) => {
        const items = indicators.filter((x) => x.group === g.key);
        if (!items.length) return "";
        const cards = items
          .map((ind) => {
            if (!ind.available) {
              return `
                <article class="ind-card">
                  <div class="ind-top">
                    <div>
                      <div class="ind-name">${escapeHtml(ind.name)}</div>
                      <div class="ind-sym">${escapeHtml(ind.symbol)}</div>
                    </div>
                  </div>
                  <div class="ind-meta-row">데이터 없음</div>
                </article>
              `;
            }
            const pct = Number(ind.change_pct || 0);
            const sign = pct > 0 ? "+" : "";
            const maHtml = [];
            if (ind.ma_pair && ind.ma_values) {
              const [sW, lW] = ind.ma_pair;
              const sV = ind.ma_values[String(sW)];
              const lV = ind.ma_values[String(lW)];
              maHtml.push(`<span class="ma-tag short">${sW}일 ${sV != null ? formatNumber(sV) : "-"}</span>`);
              maHtml.push(`<span class="ma-tag long">${lW}일 ${lV != null ? formatNumber(lV) : "-"}</span>`);
            }
            if (ind.trend_label) {
              maHtml.push(`<span class="trend-chip">${escapeHtml(ind.trend_label)}</span>`);
            } else if (ind.from_high_52w_pct !== null && ind.from_high_52w_pct !== undefined) {
              maHtml.push(`<span class="ma-tag">52주 고점대비 ${ind.from_high_52w_pct > 0 ? "+" : ""}${ind.from_high_52w_pct.toFixed(1)}%</span>`);
            }

            return `
              <article class="ind-card" data-jump-chart="chart-${escapeHtml(ind.id)}" tabindex="0" role="button">
                <div class="ind-top">
                  <div>
                    <div class="ind-name">${escapeHtml(ind.name)}</div>
                    <div class="ind-sym">${escapeHtml(ind.used_symbol || ind.symbol)} · ${escapeHtml(ind.as_of || "")}</div>
                  </div>
                  <span class="delta-badge ${deltaBadgeClass(pct)}">${sign}${pct.toFixed(2)}%</span>
                </div>
                <div class="ind-price">${formatNumber(ind.close)}</div>
                <div class="ind-meta-row">${maHtml.join("")}</div>
              </article>
            `;
          })
          .join("");

        return `
          <div>
            <div class="group-block-title">${g.label}</div>
            <div class="indicator-grid">${cards}</div>
          </div>
        `;
      })
      .join("");

    container.querySelectorAll("[data-jump-chart]").forEach((card) => {
      const jump = () => {
        const targetId = card.dataset.jumpChart;
        if (state.activeSection !== "all" && state.activeSection !== "charts") {
          setActiveSection("charts");
        }
        state.chartGroup = "all";
        updateChartGroupChips();
        renderCharts(state.snapshot);
        requestAnimationFrame(() => {
          const el = document.getElementById(targetId);
          if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
        });
      };
      card.addEventListener("click", jump);
      card.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          jump();
        }
      });
    });
  }

  function renderCharts(snap) {
    const stack = $("chartStack");
    const cards = [];

    // 1) 코스피 수급 차트 2종
    if (state.chartGroup === "all" || state.chartGroup === "investor") {
      const invCharts = snap.investor?.charts || [];
      invCharts.forEach((ch) => {
        const subText =
          ch.id === "foreign_net"
            ? `기준일 ${snap.investor?.business_date || "-"} · 누적 ${snap.investor?.cumulative_18m?.foreign_label || "-"}`
            : `개인 ${snap.investor?.cumulative_18m?.indiv_label || "-"} · 기관 ${snap.investor?.cumulative_18m?.inst_label || "-"} · 외인 ${snap.investor?.cumulative_18m?.foreign_label || "-"}`;

        cards.push(buildChartCardHtml({
          domId: `chart-${ch.id}`,
          title: ch.title,
          sub: subText,
          imgSrc: `./${ch.rel_path}`,
          lightBg: state.chartView === "png",
          canvasType: ch.id,
        }));
      });
    }

    // 2) 8개 시장 지표 차트
    (snap.indicators || []).forEach((ind) => {
      if (state.chartGroup !== "all" && state.chartGroup !== ind.group) return;
      if (!ind.available) return;
      const pct = Number(ind.change_pct || 0);
      const subParts = [`종가 ${formatNumber(ind.close)} (${pct > 0 ? "+" : ""}${pct.toFixed(2)}%)`];
      if (ind.ma_pair && ind.ma_values) {
        const [sW, lW] = ind.ma_pair;
        if (ind.ma_values[String(sW)] != null) subParts.push(`${sW}일 ${formatNumber(ind.ma_values[String(sW)])}`);
        if (ind.ma_values[String(lW)] != null) subParts.push(`${lW}일 ${formatNumber(ind.ma_values[String(lW)])}`);
      }
      cards.push(buildChartCardHtml({
        domId: `chart-${ind.id}`,
        title: `${ind.name} (${ind.used_symbol || ind.symbol})`,
        sub: subParts.join(" · "),
        imgSrc: ind.chart_image ? `./${ind.chart_image}` : "",
        lightBg: false,
        canvasType: "indicator",
        indicatorId: ind.id,
      }));
    });

    stack.innerHTML = cards.length
      ? cards.join("")
      : `<div class="empty-state"><p>선택한 카테고리에 표시할 차트가 없습니다.</p></div>`;

    // PNG 라이트박스 바인딩
    stack.querySelectorAll(".chart-img").forEach((img) => {
      img.addEventListener("click", () => {
        openLightbox(img.src, img.alt);
      });
    });

    if (state.chartView === "interactive") {
      requestAnimationFrame(() => drawAllInteractiveCanvases());
    }
  }

  function buildChartCardHtml({ domId, title, sub, imgSrc, lightBg, canvasType, indicatorId = "" }) {
    const bodyHtml =
      state.chartView === "png" && imgSrc
        ? `<img class="chart-img" src="${escapeHtml(imgSrc)}" alt="${escapeHtml(title)}" loading="lazy" />`
        : `<div class="canvas-wrap">
             <div class="canvas-tooltip hidden"></div>
             <canvas class="chart-canvas" data-canvas-type="${escapeHtml(canvasType)}" data-indicator-id="${escapeHtml(indicatorId)}"></canvas>
           </div>`;

    return `
      <article class="chart-card" id="${escapeHtml(domId)}">
        <div class="chart-card-head">
          <div class="chart-card-title">${escapeHtml(title)}</div>
          <div class="chart-card-sub">${escapeHtml(sub)}</div>
        </div>
        <div class="chart-body ${lightBg ? "light-bg" : ""}">
          ${bodyHtml}
        </div>
      </article>
    `;
  }

  /* ---------------- Interactive Canvas Charts ---------------- */
  function drawAllInteractiveCanvases() {
    document.querySelectorAll(".chart-canvas").forEach((canvas) => {
      const type = canvas.dataset.canvasType;
      const indId = canvas.dataset.indicatorId;
      if (type === "foreign_net") {
        setupInvestorCanvas(canvas, "foreign_net");
      } else if (type === "investor_all") {
        setupInvestorCanvas(canvas, "investor_all");
      } else if (type === "indicator") {
        const ind = (state.snapshot?.indicators || []).find((x) => x.id === indId);
        if (ind) setupIndicatorCanvas(canvas, ind);
      }
    });
  }

  function prepareCanvas(canvas) {
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(280, Math.floor(rect.width));
    const h = Math.max(240, Math.floor(rect.height));
    const dpr = window.devicePixelRatio || 1;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  function setupIndicatorCanvas(canvas, ind) {
    const series = ind.series || [];
    if (!series.length) return;
    const tooltip = canvas.parentElement.querySelector(".canvas-tooltip");

    const draw = (hoverIdx = -1) => {
      const { ctx, w, h } = prepareCanvas(canvas);
      const pad = { top: 20, right: 62, bottom: 28, left: 12 };
      const plotW = w - pad.left - pad.right;
      const plotH = h - pad.top - pad.bottom;

      ctx.fillStyle = "#131722";
      ctx.fillRect(0, 0, w, h);

      let minY = Infinity;
      let maxY = -Infinity;
      series.forEach((d) => {
        const lo = ind.chart_mode === "area" ? d.close : Math.min(d.low, d.close);
        const hi = ind.chart_mode === "area" ? d.close : Math.max(d.high, d.close);
        if (lo < minY) minY = lo;
        if (hi > maxY) maxY = hi;
        if (d.ma_short != null) {
          minY = Math.min(minY, d.ma_short);
          maxY = Math.max(maxY, d.ma_short);
        }
        if (d.ma_long != null) {
          minY = Math.min(minY, d.ma_long);
          maxY = Math.max(maxY, d.ma_long);
        }
      });
      if (ind.id === "fear_greed") {
        minY = Math.min(0, minY);
        maxY = Math.max(100, maxY);
      } else if (Array.isArray(ind.ref_lines) && ind.ref_lines.length) {
        ind.ref_lines.forEach((rl) => {
          minY = Math.min(minY, rl.value * 0.9);
          maxY = Math.max(maxY, rl.value * 1.1);
        });
      }
      const span = maxY - minY || 1;
      minY -= span * 0.06;
      maxY += span * 0.06;

      const xAt = (i) => pad.left + (i / Math.max(1, series.length - 1)) * plotW;
      const yAt = (v) => pad.top + ((maxY - v) / (maxY - minY)) * plotH;

      // Grid & Y labels
      ctx.strokeStyle = "#252b3b";
      ctx.lineWidth = 1;
      ctx.fillStyle = "#94a3b8";
      ctx.font = "11px sans-serif";
      for (let g = 0; g <= 4; g++) {
        const y = pad.top + (g / 4) * plotH;
        const val = maxY - (g / 4) * (maxY - minY);
        ctx.beginPath();
        ctx.moveTo(pad.left, y);
        ctx.lineTo(w - pad.right, y);
        ctx.stroke();
        ctx.fillText(formatNumber(val, val >= 100 ? 0 : 2), w - pad.right + 6, y + 4);
      }

      // X labels
      const xSteps = 5;
      for (let s = 0; s <= xSteps; s++) {
        const idx = Math.round((s / xSteps) * (series.length - 1));
        const x = xAt(idx);
        ctx.fillText(series[idx].date.slice(5), Math.max(pad.left, x - 16), h - 8);
      }

      if (ind.chart_mode === "area") {
        ctx.beginPath();
        series.forEach((d, i) => {
          const x = xAt(i);
          const y = yAt(d.close);
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.strokeStyle = "#4fc3f7";
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.lineTo(xAt(series.length - 1), pad.top + plotH);
        ctx.lineTo(xAt(0), pad.top + plotH);
        ctx.closePath();
        const grad = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotH);
        grad.addColorStop(0, "rgba(79, 195, 247, 0.28)");
        grad.addColorStop(1, "rgba(79, 195, 247, 0.02)");
        ctx.fillStyle = grad;
        ctx.fill();

        if (Array.isArray(ind.ref_lines) && ind.ref_lines.length) {
          ind.ref_lines.forEach((rl) => {
            const ry = yAt(rl.value);
            ctx.save();
            ctx.strokeStyle = rl.color || "#ffb74d";
            ctx.setLineDash([5, 4]);
            ctx.lineWidth = 1.2;
            ctx.beginPath();
            ctx.moveTo(pad.left, ry);
            ctx.lineTo(w - pad.right, ry);
            ctx.stroke();
            ctx.setLineDash([]);
            ctx.fillStyle = rl.color || "#ffb74d";
            ctx.font = "bold 10.5px sans-serif";
            ctx.fillText(rl.label, pad.left + 6, ry - 4);
            ctx.restore();
          });
        }
      } else {
        const candleW = Math.max(2, Math.min(8, (plotW / series.length) * 0.65));
        series.forEach((d, i) => {
          const x = xAt(i);
          const isUp = d.close >= d.open;
          const color = isUp ? "#ff5252" : "#448aff";
          ctx.strokeStyle = color;
          ctx.fillStyle = color;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(x, yAt(d.high));
          ctx.lineTo(x, yAt(d.low));
          ctx.stroke();
          const topY = yAt(Math.max(d.open, d.close));
          const botY = yAt(Math.min(d.open, d.close));
          ctx.fillRect(x - candleW / 2, topY, candleW, Math.max(1.5, botY - topY));
        });
      }

      // MA Lines
      const drawLine = (key, color) => {
        ctx.beginPath();
        let started = false;
        series.forEach((d, i) => {
          if (d[key] == null) return;
          const x = xAt(i);
          const y = yAt(d[key]);
          if (!started) {
            ctx.moveTo(x, y);
            started = true;
          } else {
            ctx.lineTo(x, y);
          }
        });
        if (started) {
          ctx.strokeStyle = color;
          ctx.lineWidth = 1.6;
          ctx.stroke();
        }
      };
      drawLine("ma_short", "#ffb74d");
      drawLine("ma_long", "#66bb6a");

      // Hover Crosshair
      if (hoverIdx >= 0 && hoverIdx < series.length) {
        const d = series[hoverIdx];
        const x = xAt(hoverIdx);
        const y = yAt(d.close);
        ctx.strokeStyle = "rgba(255,255,255,0.35)";
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(x, pad.top);
        ctx.lineTo(x, pad.top + plotH);
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fill();

        const lines = [`<strong>${d.date}</strong>`, `종가: ${formatNumber(d.close)}`];
        if (ind.ma_pair) {
          if (d.ma_short != null) lines.push(`${ind.ma_pair[0]}일선: ${formatNumber(d.ma_short)}`);
          if (d.ma_long != null) lines.push(`${ind.ma_pair[1]}일선: ${formatNumber(d.ma_long)}`);
        }
        tooltip.innerHTML = lines.join("<br/>");
        tooltip.classList.remove("hidden");
      } else {
        tooltip.classList.add("hidden");
      }
    };

    const handleMove = (clientX) => {
      const rect = canvas.getBoundingClientRect();
      const relX = clientX - rect.left - 12;
      const plotW = Math.max(1, rect.width - 74);
      const ratio = Math.max(0, Math.min(1, relX / plotW));
      const idx = Math.round(ratio * (series.length - 1));
      draw(idx);
    };

    canvas.onmousemove = (e) => handleMove(e.clientX);
    canvas.onmouseleave = () => draw(-1);
    canvas.ontouchmove = (e) => {
      if (e.touches[0]) handleMove(e.touches[0].clientX);
    };
    canvas.ontouchend = () => draw(-1);
    draw(-1);
  }

  function setupInvestorCanvas(canvas, mode) {
    const series = state.snapshot?.investor?.weekly_series || [];
    if (!series.length) return;
    const tooltip = canvas.parentElement.querySelector(".canvas-tooltip");

    const linesSpec =
      mode === "foreign_net"
        ? [
            { key: "foreign_cum", label: "외국인 누적", color: "#ff5c5c", width: 2.2 },
            { key: "foreign_ma4", label: "4주 이평선", color: "#539bf5", width: 2.0 },
          ]
        : [
            { key: "foreign_cum", label: "외국인", color: "#ff5c5c", width: 2.1 },
            { key: "inst_cum", label: "기관", color: "#539bf5", width: 2.0 },
            { key: "indiv_cum", label: "개인", color: "#6ee7b7", width: 2.0 },
            { key: "pension_cum", label: "연기금", color: "#94a3b8", width: 1.5 },
          ];

    const draw = (hoverIdx = -1) => {
      const { ctx, w, h } = prepareCanvas(canvas);
      const pad = { top: 24, right: 68, bottom: 28, left: 12 };
      const plotW = w - pad.left - pad.right;
      const plotH = h - pad.top - pad.bottom;

      ctx.fillStyle = "#131722";
      ctx.fillRect(0, 0, w, h);

      let minY = 0;
      let maxY = 0;
      series.forEach((d) => {
        linesSpec.forEach((sp) => {
          const v = Number(d[sp.key] || 0);
          if (v < minY) minY = v;
          if (v > maxY) maxY = v;
        });
      });
      const span = maxY - minY || 1;
      minY -= span * 0.08;
      maxY += span * 0.08;

      const xAt = (i) => pad.left + (i / Math.max(1, series.length - 1)) * plotW;
      const yAt = (v) => pad.top + ((maxY - v) / (maxY - minY)) * plotH;

      // Grid
      ctx.strokeStyle = "#252b3b";
      ctx.lineWidth = 1;
      ctx.fillStyle = "#94a3b8";
      ctx.font = "11px sans-serif";
      for (let g = 0; g <= 4; g++) {
        const y = pad.top + (g / 4) * plotH;
        const val = maxY - (g / 4) * (maxY - minY);
        ctx.beginPath();
        ctx.moveTo(pad.left, y);
        ctx.lineTo(w - pad.right, y);
        ctx.stroke();
        ctx.fillText(formatUkValue(val), w - pad.right + 4, y + 4);
      }

      // Zero line
      const y0 = yAt(0);
      ctx.strokeStyle = "rgba(255,255,255,0.25)";
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(pad.left, y0);
      ctx.lineTo(w - pad.right, y0);
      ctx.stroke();
      ctx.setLineDash([]);

      // X labels
      const xSteps = 5;
      for (let s = 0; s <= xSteps; s++) {
        const idx = Math.round((s / xSteps) * (series.length - 1));
        ctx.fillText(series[idx].date.slice(2, 7), Math.max(pad.left, xAt(idx) - 16), h - 8);
      }

      // Legend top-left
      let lx = pad.left + 4;
      linesSpec.forEach((sp) => {
        ctx.fillStyle = sp.color;
        ctx.fillRect(lx, 7, 10, 4);
        ctx.fillStyle = "#cbd5e1";
        ctx.fillText(sp.label, lx + 14, 13);
        lx += sp.label.length * 12 + 28;
      });

      // Lines
      linesSpec.forEach((sp) => {
        ctx.beginPath();
        series.forEach((d, i) => {
          const x = xAt(i);
          const y = yAt(Number(d[sp.key] || 0));
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.strokeStyle = sp.color;
        ctx.lineWidth = sp.width;
        ctx.stroke();
      });

      if (hoverIdx >= 0 && hoverIdx < series.length) {
        const d = series[hoverIdx];
        const x = xAt(hoverIdx);
        ctx.strokeStyle = "rgba(255,255,255,0.35)";
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(x, pad.top);
        ctx.lineTo(x, pad.top + plotH);
        ctx.stroke();
        ctx.setLineDash([]);

        const rows = [`<strong>${d.date} (주간)</strong>`];
        linesSpec.forEach((sp) => {
          rows.push(`<span style="color:${sp.color}">●</span> ${sp.label}: ${formatUkValue(d[sp.key])}`);
        });
        tooltip.innerHTML = rows.join("<br/>");
        tooltip.classList.remove("hidden");
      } else {
        tooltip.classList.add("hidden");
      }
    };

    const handleMove = (clientX) => {
      const rect = canvas.getBoundingClientRect();
      const relX = clientX - rect.left - 12;
      const plotW = Math.max(1, rect.width - 80);
      const ratio = Math.max(0, Math.min(1, relX / plotW));
      draw(Math.round(ratio * (series.length - 1)));
    };

    canvas.onmousemove = (e) => handleMove(e.clientX);
    canvas.onmouseleave = () => draw(-1);
    canvas.ontouchmove = (e) => {
      if (e.touches[0]) handleMove(e.touches[0].clientX);
    };
    canvas.ontouchend = () => draw(-1);
    draw(-1);
  }

  /* ---------------- Calendar & Analyses ---------------- */
  function renderCalendar(cal) {
    if (!cal) return;
    $("calendarHeading").textContent = `3. 주요일정 (${cal.year}년 ${String(cal.month).padStart(2, "0")}월)`;

    const weeksHtml = (cal.weeks || [])
      .map((week) => {
        const tds = week
          .map((cell) => {
            if (!cell.day) return "<td></td>";
            const dayCls = cell.weekday === 6 ? "sun" : cell.weekday === 5 ? "sat" : "";
            const tdCls = cell.is_today ? "cal-cell-today" : "";
            const todayBadge = cell.is_today ? `<span class="today-pill">오늘</span>` : "";
            const evTags = (cell.events || [])
              .map(
                (ev) =>
                  `<div class="cal-ev-tag ${escapeHtml(ev.category)}" title="${escapeHtml(ev.title)}" data-ev-date="${escapeHtml(cell.date)}">• ${escapeHtml(ev.short_label)}</div>`
              )
              .join("");
            return `
              <td class="${tdCls}">
                <div class="cal-day-num ${dayCls}">${cell.day}일${todayBadge}</div>
                ${evTags}
              </td>
            `;
          })
          .join("");
        return `<tr>${tds}</tr>`;
      })
      .join("");

    $("calendarGridWrap").innerHTML = `
      <table class="cal-table">
        <thead>
          <tr>
            <th>월</th><th>화</th><th>수</th><th>목</th><th>금</th>
            <th class="sat">토</th><th class="sun">일</th>
          </tr>
        </thead>
        <tbody>${weeksHtml}</tbody>
      </table>
    `;

    const events = cal.month_events || [];
    $("monthEventsList").innerHTML = `
      <h3>이번 달 주요 일정 상세</h3>
      ${
        events.length
          ? events
              .map(
                (ev) => `
            <div class="event-item" data-detail-date="${escapeHtml(ev.date)}">
              <span class="event-date-pill ${escapeHtml(ev.category || "global")}">${escapeHtml(ev.date)}</span>
              <div>
                <div class="event-title">${escapeHtml(ev.title)}</div>
                ${ev.note ? `<div class="event-note">${escapeHtml(ev.note)}</div>` : ""}
              </div>
            </div>`
              )
              .join("")
          : `<p class="section-sub">등록된 이번 달 주요 일정이 없습니다. (<code>data/economic_calendar.json</code>에서 추가 가능)</p>`
      }
    `;

    $("calendarGridWrap").querySelectorAll(".cal-ev-tag").forEach((tag) => {
      tag.addEventListener("click", () => {
        const d = tag.dataset.evDate;
        const target = $("monthEventsList").querySelector(`[data-detail-date="${d}"]`);
        if (target) {
          target.scrollIntoView({ behavior: "smooth", block: "center" });
          target.style.background = "var(--accent-soft)";
          setTimeout(() => { target.style.background = ""; }, 1200);
        }
      });
    });

    const analyses = cal.past_analyses || [];
    $("pastAnalysisList").innerHTML = analyses.length
      ? analyses
          .map(
            (item) => `
          <article class="analysis-card ${escapeHtml(item.category || "global")}">
            <div class="analysis-head">
              <div class="analysis-title">${escapeHtml(item.title)}</div>
              <span class="analysis-date">${escapeHtml(item.date)} 발표</span>
            </div>
            <div class="analysis-row">
              <strong>예상</strong><br/>${renderInlineMd(item.expected)}
            </div>
            <div class="analysis-row">
              <strong>실제</strong><br/>${renderInlineMd(item.actual)}
            </div>
            <div class="analysis-row">
              <strong>결론적인 영향성</strong><br/>${renderInlineMd(item.impact)}
            </div>
          </article>`
          )
          .join("")
      : `<div class="empty-state"><p>등록된 지나간 일정 결과 분석이 없습니다.</p></div>`;

    // 사전 가설 & AI 점검 · 복기 렌더링
    const hyps = cal.hypotheses || [];
    const hypBlock = $("hypothesisBlock");
    if (hyps.length) {
      hypBlock.classList.remove("hidden");
      $("hypothesisList").innerHTML = hyps
        .map((h) => {
          const isReviewed = h.status === "reviewed";
          const statusLabel = isReviewed ? "✅ 발표 후 AI 복기 완료" : "⏳ 발표 대기 · 1차 점검";
          return `
            <article class="hyp-card">
              <div class="analysis-head">
                <div class="analysis-title">${escapeHtml(h.event_title)} (${escapeHtml(h.target_date)} 발표)</div>
                <span class="hyp-status-pill ${isReviewed ? "reviewed" : ""}">${statusLabel} · 작성 ${escapeHtml(h.written_date)}</span>
              </div>
              <div class="analysis-row">
                <strong>내 사전 가설 (예상 상회 시)</strong><br/>${renderInlineMd(h.above_scenario || "-")}
              </div>
              <div class="analysis-row">
                <strong>내 사전 가설 (예상 하회 시)</strong><br/>${renderInlineMd(h.below_scenario || "-")}
              </div>
              ${h.consensus ? `<div class="analysis-row"><strong>시장 컨센서스</strong><br/>${renderInlineMd(h.consensus)}</div>` : ""}
              ${h.actual_result ? `<div class="analysis-row"><strong>실제 발표 결과</strong><br/>${renderInlineMd(h.actual_result)}</div>` : ""}
              ${h.market_reaction ? `<div class="analysis-row"><strong>시장 반응</strong><br/>${renderInlineMd(h.market_reaction)}</div>` : ""}
              ${h.ai_feedback ? `<div class="analysis-row"><strong>🤖 AI 점검 · 복기</strong><br/>${renderInlineMd(h.ai_feedback)}</div>` : ""}
            </article>
          `;
        })
        .join("");
    } else {
      hypBlock.classList.add("hidden");
    }

    // D-1 ~ D-2 사전 가설 작성 알림
    const alerts = cal.upcoming_alerts || [];
    const alertBox = $("upcomingAlertBox");
    if (alerts.length) {
      alertBox.classList.remove("hidden");
      alertBox.innerHTML = alerts
        .map(
          (a) =>
            `<div>🔔 <strong>[${escapeHtml(a.d_day)} 사전 가설 알림]</strong> <code>${escapeHtml(a.date)}</code> <strong>${escapeHtml(a.title)}</strong> 예정! 발표 전에 아래 메모란에 <code>[사전 가설]</code>을 미리 적어두세요.</div>`
        )
        .join("");
    } else {
      alertBox.classList.add("hidden");
    }
  }

  /* ---------------- Memo Persistence ---------------- */
  function getMemoStorageKey(dateStr) {
    return `${STORAGE_KEYS.memoPrefix}${dateStr}`;
  }

  function loadMemoForDate(dateStr) {
    const raw = localStorage.getItem(getMemoStorageKey(dateStr));
    if (raw) {
      try {
        const parsed = JSON.parse(raw);
        $("memoWeekly").value = parsed.weekly || "";
        $("memoPersonal").value = parsed.personal || "";
        $("memoSaveState").textContent = parsed.updatedAt ? `저장됨 (${parsed.updatedAt})` : "로컬 저장됨";
        $("memoSaveState").classList.add("saved");
        return;
      } catch {
        // fallback below
      }
    }
    $("memoWeekly").value = "";
    $("memoPersonal").value = "";
    $("memoSaveState").textContent = "자동 저장 대기";
    $("memoSaveState").classList.remove("saved");
  }

  function saveMemoForCurrentDate() {
    if (!state.currentDate) return;
    const nowTime = new Date().toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" });
    const payload = {
      weekly: $("memoWeekly").value,
      personal: $("memoPersonal").value,
      updatedAt: nowTime,
    };
    localStorage.setItem(getMemoStorageKey(state.currentDate), JSON.stringify(payload));
    $("memoSaveState").textContent = `자동 저장됨 (${nowTime})`;
    $("memoSaveState").classList.add("saved");
    refreshPreviewIfOpen();
  }

  /* ---------------- Obsidian Markdown Generator ---------------- */
  function buildMemoMarkdownBlock() {
    const weekly = $("memoWeekly").value.trim();
    const personal = $("memoPersonal").value.trim();
    const lines = ["## 4. 주간 체크 & 내 메모"];
    lines.push(`- **주간 흐름 & 4주선 / 이벤트 체크:**${weekly ? "\n  " + weekly.replace(/\n/g, "\n  ") : ""}`);
    lines.push(`- **내 메모 (태블릿/모바일에서 작성):**${personal ? "\n  " + personal.replace(/\n/g, "\n  ") : ""}`);
    return lines.join("\n");
  }

  function buildObsidianCalendarMd(cal) {
    if (!cal) return "";
    const lines = [
      `#### 📅 ${cal.year}년 ${String(cal.month).padStart(2, "0")}월 주요 경제일정`,
      "<div style='font-size:11px; margin-bottom:6px;'><span style='color:#ffd54f; font-weight:700;'>■ 노란색</span>: 미장·글로벌 주요일정 &nbsp;|&nbsp; <span style='color:#81c784; font-weight:700;'>■ 초록색</span>: 국장·리밸런싱/수급 일정</div>",
    ];
    const events = cal.month_events || [];
    if (events.length) {
      lines.push("**이번 달 주요 일정 상세**");
      events.forEach((ev) => lines.push(`- **\`${ev.date}\`** — **${ev.title}**`));
    } else {
      lines.push("- 이번 달 등록된 주요 일정이 없습니다.");
    }
    return lines.join("\n");
  }

  function buildObsidianNoteMarkdown(imageModeOverride = null) {
    const snap = state.snapshot;
    if (!snap) return "";

    const imageMode = imageModeOverride || $("selectImageMode").value || "remote";
    const baseUrl = getPublicBaseUrl();

    const summaryLines = (snap.indicators || []).map((ind) => ind.summary_markdown);
    if (snap.investor?.summary_markdown) {
      summaryLines.push(snap.investor.summary_markdown);
    }

    const embedChart = (title, relPath) => {
      const filename = relPath.split("/").pop();
      if (imageMode === "remote" && baseUrl) {
        return `### ${title}\n![${title}](${baseUrl}/${relPath.replace(/^\.?\//, "")})`;
      }
      return `### ${title}\n![[charts/${filename}]]`;
    };

    const chartBlocks = [];
    if (imageMode !== "text_only") {
      (snap.investor?.charts || []).forEach((ch) => {
        if (ch.rel_path) chartBlocks.push(embedChart(ch.title, ch.rel_path));
      });
      (snap.indicators || []).forEach((ind) => {
        if (ind.chart_image) chartBlocks.push(embedChart(ind.name, ind.chart_image));
      });
    }

    const analyses = snap.calendar?.past_analyses || [];
    const pastMd = analyses.length
      ? analyses
          .map(
            (a) =>
              `- **${a.date} - ${a.title}:**\n  - **예상:** ${a.expected}\n  - **실제:** ${a.actual}\n  - **결론적인 영향성:** ${a.impact}`
          )
          .join("\n\n")
      : "- 등록된 지나간 일정 결과 분석이 없습니다.";

    const hyps = snap.calendar?.hypotheses || [];
    const hypMd = hyps.length
      ? hyps
          .map((h) => {
            const badge = h.status === "reviewed" ? "✅ 복기 완료" : "⏳ 발표 대기 / 1차 점검";
            const rows = [
              `- **대상 지표 / 발표일:** ${h.event_title} / \`${h.target_date}\` *(작성일: \`${h.written_date}\` · ${badge})*`,
              `  - **예상 상회 시 시나리오:** ${h.above_scenario || "-"}`,
              `  - **예상 하회 시 시나리오:** ${h.below_scenario || "-"}`,
            ];
            if (h.consensus) rows.push(`  - **시장 컨센서스:** ${h.consensus}`);
            if (h.actual_result) rows.push(`  - **실제 발표 결과:** ${h.actual_result}`);
            if (h.market_reaction) rows.push(`  - **시장 반응:** ${h.market_reaction}`);
            if (h.ai_feedback) rows.push(`  - **🤖 AI 점검 · 복기:** ${h.ai_feedback}`);
            return rows.join("\n");
          })
          .join("\n\n")
      : "";

    const parts = [
      `---`,
      `date: ${snap.date}`,
      `tags:`,
      `  - 지표추적`,
      `  - 시장분석`,
      `  - 코스피수급`,
      `investor_date: ${snap.investor?.business_date || snap.date}`,
      `---`,
      ``,
      `# 📊 ${snap.date} 지표 추적 노트`,
      ``,
      `## 1. 주요 지표 요약`,
      summaryLines.join("\n"),
      ``,
    ];

    if (chartBlocks.length) {
      parts.push(`## 2. 시장 · 수급 차트 보기`, chartBlocks.join("\n\n"), ``);
    }

    parts.push(
      `## 3. 주요일정`,
      buildObsidianCalendarMd(snap.calendar),
      ``,
      `### 지나간 주요 일정 결과 분석`,
      pastMd,
      ``
    );

    if (hypMd) {
      parts.push(`### 📝 사전 가설 & 🤖 AI 점검 · 복기`, hypMd, ``);
    }

    parts.push(buildMemoMarkdownBlock(), ``);

    return parts.join("\n");
  }

  function refreshPreviewIfOpen() {
    const box = $("mdPreviewBox");
    if (!box.classList.contains("hidden")) {
      box.textContent = buildObsidianNoteMarkdown();
    }
  }

  async function copyToClipboard(text) {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  }

  async function handleCopyObsidian() {
    const md = buildObsidianNoteMarkdown();
    if (!md) return;
    await copyToClipboard(md);
    const mode = $("selectImageMode").value;
    const hint = mode === "remote" ? "원격 차트 이미지 포함" : mode === "wikilink" ? "로컬 위키링크 포함" : "텍스트 요약";
    showToast(`📋 옵시디언 마크다운 복사 완료! (${hint})`);
  }

  async function handleOpenObsidianApp() {
    if (!state.snapshot) return;
    const vault = ($("inputVaultName").value || "Obsidian Vault").trim();
    const folder = ($("inputVaultFolder").value || "지표노트").trim().replace(/^\/|\/$/g, "");
    const fileName = `${state.snapshot.date}_지표추적`;
    const filePath = folder ? `${folder}/${fileName}` : fileName;
    const md = buildObsidianNoteMarkdown();

    const fullUri =
      `obsidian://new?vault=${encodeURIComponent(vault)}` +
      `&file=${encodeURIComponent(filePath)}` +
      `&content=${encodeURIComponent(md)}` +
      `&overwrite=true`;

    // 모바일·브라우저 URI 길이 제한 방어 (약 7,500자 초과 시 클립보드 복사 + 노트 생성 열기)
    if (fullUri.length > 7500) {
      await copyToClipboard(md);
      const shortUri =
        `obsidian://new?vault=${encodeURIComponent(vault)}` +
        `&file=${encodeURIComponent(filePath)}`;
      showToast("📋 내용이 길어 클립보드에 복사했습니다! 옵시디언이 열리면 붙여넣기(Ctrl+V / 길게 눌러 붙여넣기) 하세요.", 4200);
      window.location.href = shortUri;
      return;
    }

    showToast(`🟣 옵시디언(${vault}/${filePath})으로 전송합니다...`);
    window.location.href = fullUri;
  }

  async function handleDownloadOrShareMd() {
    if (!state.snapshot) return;
    const md = buildObsidianNoteMarkdown();
    const filename = `${state.snapshot.date}_지표추적.md`;
    const file = new File([md], filename, { type: "text/markdown;charset=utf-8" });

    // 모바일 Web Share API 파일 공유 지원 시 (iOS/Android에서 옵시디언/파일 앱으로 바로 넘기기 편함!)
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      try {
        await navigator.share({
          title: `${state.snapshot.date} 지표 추적 노트`,
          files: [file],
        });
        showToast("📤 공유 시트로 노트를 전송했습니다.");
        return;
      } catch (err) {
        if (err.name === "AbortError") return;
      }
    }

    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast(`⬇️ ${filename} 다운로드 완료!`);
  }

  /* ---------------- GitHub Cloud Sync (Actions + Vault Memo) ---------------- */
  function getGhSettings() {
    return {
      repo: ($("inputRepo").value || "").trim(),
      branch: ($("inputBranch").value || "main").trim(),
      pat: ($("inputPat").value || "").trim(),
    };
  }

  function saveGhSettings() {
    const { repo, branch, pat } = getGhSettings();
    localStorage.setItem(STORAGE_KEYS.ghRepo, repo);
    localStorage.setItem(STORAGE_KEYS.ghBranch, branch || "main");
    localStorage.setItem(STORAGE_KEYS.ghPat, pat);
    updateActionsDirectLink();
    showToast("✅ GitHub 연동 설정을 저장했습니다.");
  }

  function updateActionsDirectLink() {
    const repo = ($("inputRepo").value || "").trim();
    $("linkActionsDirect").href = repo
      ? `https://github.com/${repo}/actions/workflows/daily-indicators.yml`
      : "https://github.com";
  }

  function setModalStatus(msg, type = "") {
    const el = $("modalStatus");
    el.textContent = msg;
    el.className = `modal-status ${type}`;
    el.classList.remove("hidden");
  }

  async function triggerRemoteWorkflow() {
    saveGhSettings();
    const { repo, branch, pat } = getGhSettings();
    if (!repo || !repo.includes("/")) {
      setModalStatus("GitHub 저장소를 owner/repo 형식으로 입력해 주세요.", "err");
      return;
    }
    if (!pat) {
      setModalStatus("토큰이 없습니다. 왼쪽 'GitHub Actions 열기' 버튼으로 직접 실행하거나 토큰을 입력하세요.", "err");
      return;
    }

    setModalStatus("GitHub Actions 워크플로우 실행을 요청 중입니다...");
    try {
      const resp = await fetch(
        `https://api.github.com/repos/${repo}/actions/workflows/daily-indicators.yml/dispatches`,
        {
          method: "POST",
          headers: {
            Accept: "application/vnd.github+json",
            Authorization: `Bearer ${pat}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ ref: branch || "main" }),
        }
      );
      if (resp.status === 204) {
        setModalStatus("✅ 최신 지표 수집이 시작되었습니다! 약 1~2분 뒤 새로고침하면 반영됩니다.", "ok");
        showToast("▶ GitHub Actions 최신화 실행 시작!");
      } else {
        const body = await resp.text();
        setModalStatus(`실행 실패 (HTTP ${resp.status}): ${body.slice(0, 140)}`, "err");
      }
    } catch (err) {
      setModalStatus(`네트워크 오류: ${err.message}`, "err");
    }
  }

  function utf8ToBase64(str) {
    const bytes = new TextEncoder().encode(str);
    let bin = "";
    bytes.forEach((b) => { bin += String.fromCharCode(b); });
    return btoa(bin);
  }

  function base64ToUtf8(b64) {
    const bin = atob(b64.replace(/\n/g, ""));
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    return new TextDecoder().decode(bytes);
  }

  async function pushMemoToGitHubVault() {
    if (!state.snapshot) return;
    const { repo, branch, pat } = getGhSettings();
    if (!repo || !pat) {
      openRemoteModal();
      setModalStatus("GitHub 볼트에 저장하려면 저장소(owner/repo)와 Contents 권한 토큰을 먼저 입력해 주세요.", "err");
      return;
    }

    const dateStr = state.snapshot.date;
    const filePath = `vault/지표노트/${dateStr}_지표추적.md`;
    const apiPath = `https://api.github.com/repos/${repo}/contents/${filePath.split("/").map(encodeURIComponent).join("/")}`;
    const mdContent = buildObsidianNoteMarkdown("remote");

    showToast("☁️ GitHub 볼트에 노트를 저장하는 중...");
    try {
      // 기존 파일 SHA 조회
      let sha = undefined;
      const getResp = await fetch(`${apiPath}?ref=${encodeURIComponent(branch)}`, {
        headers: {
          Accept: "application/vnd.github+json",
          Authorization: `Bearer ${pat}`,
        },
      });
      if (getResp.ok) {
        const existing = await getResp.json();
        sha = existing.sha;
      }

      const putResp = await fetch(apiPath, {
        method: "PUT",
        headers: {
          Accept: "application/vnd.github+json",
          Authorization: `Bearer ${pat}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          message: `memo(${dateStr}): update indicator note from web dashboard`,
          content: utf8ToBase64(mdContent),
          branch,
          ...(sha ? { sha } : {}),
        }),
      });

      if (putResp.ok) {
        showToast("☁️ GitHub 볼트(vault/지표노트)에 저장 완료! PC·모바일 Obsidian Git과 바로 동기화됩니다.", 3800);
      } else {
        const errText = await putResp.text();
        showToast(`저장 실패 (HTTP ${putResp.status}): Contents 권한을 확인하세요.`, 3600);
        console.error(errText);
      }
    } catch (err) {
      showToast(`GitHub 저장 오류: ${err.message}`);
    }
  }

  async function pullMemoFromGitHubVault() {
    if (!state.snapshot) return;
    const { repo, branch, pat } = getGhSettings();
    if (!repo) {
      openRemoteModal();
      setModalStatus("GitHub 저장소(owner/repo)를 먼저 입력해 주세요.", "err");
      return;
    }

    const dateStr = state.snapshot.date;
    const filePath = `vault/지표노트/${dateStr}_지표추적.md`;
    const apiPath = `https://api.github.com/repos/${repo}/contents/${filePath.split("/").map(encodeURIComponent).join("/")}?ref=${encodeURIComponent(branch)}`;

    showToast("☁️ GitHub 볼트에서 메모를 불러오는 중...");
    try {
      const headers = { Accept: "application/vnd.github+json" };
      if (pat) headers.Authorization = `Bearer ${pat}`;
      const resp = await fetch(apiPath, { headers });
      if (!resp.ok) {
        showToast("해당 날짜의 GitHub 볼트 노트가 아직 없습니다.");
        return;
      }
      const data = await resp.json();
      const text = base64ToUtf8(data.content || "");
      const marker = "## 4. 주간 체크 & 내 메모";
      if (!text.includes(marker)) {
        showToast("노트에 메모 섹션이 없습니다.");
        return;
      }
      const bottom = text.slice(text.indexOf(marker));
      const weeklyMatch = bottom.match(/- \*\*주간 흐름[^*]*\*\*:?([\s\S]*?)(?=\n- \*\*내 메모|$)/);
      const personalMatch = bottom.match(/- \*\*내 메모[^*]*\*\*:?([\s\S]*)$/);

      const cleanLines = (s) =>
        (s || "")
          .trim()
          .split("\n")
          .map((l) => l.replace(/^\s{2}/, ""))
          .join("\n")
          .trim();

      $("memoWeekly").value = cleanLines(weeklyMatch?.[1]);
      $("memoPersonal").value = cleanLines(personalMatch?.[1]);
      saveMemoForCurrentDate();
      showToast("☁️ GitHub 볼트에서 메모를 불러왔습니다!");
    } catch (err) {
      showToast(`불러오기 실패: ${err.message}`);
    }
  }

  /* ---------------- UI Helpers & Events ---------------- */
  function setActiveSection(sec) {
    state.activeSection = sec;
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.section === sec);
    });
    applySectionVisibility();
  }

  function updateChartGroupChips() {
    $("chartCategoryBar").querySelectorAll(".chip").forEach((ch) => {
      ch.classList.toggle("active", ch.dataset.group === state.chartGroup);
    });
  }

  function openLightbox(src, caption) {
    $("lightboxImg").src = src;
    $("lightboxCaption").textContent = caption || "";
    $("lightbox").classList.remove("hidden");
  }

  function closeLightbox() {
    $("lightbox").classList.add("hidden");
    $("lightboxImg").src = "";
  }

  function openRemoteModal() {
    $("modalStatus").classList.add("hidden");
    $("remoteModal").classList.remove("hidden");
  }

  function closeRemoteModal() {
    $("remoteModal").classList.add("hidden");
  }

  function bindEvents() {
    $("btnTheme").addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      applyTheme(next);
    });
    $("btnFontSize").addEventListener("click", cycleFontSize);

    $("btnPrevDate").addEventListener("click", () => {
      const idx = state.dates.indexOf(state.currentDate);
      if (idx >= 0 && idx < state.dates.length - 1) loadDate(state.dates[idx + 1]);
    });
    $("btnNextDate").addEventListener("click", () => {
      const idx = state.dates.indexOf(state.currentDate);
      if (idx > 0) loadDate(state.dates[idx - 1]);
    });
    $("dateSelect").addEventListener("change", (e) => {
      if (e.target.value) loadDate(e.target.value);
    });

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => setActiveSection(btn.dataset.section));
    });

    document.querySelectorAll("[data-chart-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.chartView = btn.dataset.chartView;
        document.querySelectorAll("[data-chart-view]").forEach((b) =>
          b.classList.toggle("active", b.dataset.chartView === state.chartView)
        );
        renderCharts(state.snapshot);
      });
    });

    $("chartCategoryBar").querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        state.chartGroup = chip.dataset.group;
        updateChartGroupChips();
        renderCharts(state.snapshot);
      });
    });

    // Memo auto-save
    ["memoWeekly", "memoPersonal"].forEach((id) => {
      $(id).addEventListener("input", () => {
        clearTimeout(saveMemoForCurrentDate._t);
        saveMemoForCurrentDate._t = setTimeout(saveMemoForCurrentDate, 350);
      });
    });

    // Obsidian preference persistence
    $("selectImageMode").addEventListener("change", (e) => {
      localStorage.setItem(STORAGE_KEYS.imageMode, e.target.value);
      refreshPreviewIfOpen();
    });
    $("inputVaultName").addEventListener("input", (e) => {
      localStorage.setItem(STORAGE_KEYS.vaultName, e.target.value);
    });
    $("inputVaultFolder").addEventListener("input", (e) => {
      localStorage.setItem(STORAGE_KEYS.vaultFolder, e.target.value);
    });

    // Obsidian export buttons
    $("btnCopyObsidian").addEventListener("click", handleCopyObsidian);
    $("btnOpenObsidianApp").addEventListener("click", handleOpenObsidianApp);
    $("btnDownloadMd").addEventListener("click", handleDownloadOrShareMd);
    $("btnPreviewMd").addEventListener("click", () => {
      const box = $("mdPreviewBox");
      box.classList.toggle("hidden");
      if (!box.classList.contains("hidden")) {
        box.textContent = buildObsidianNoteMarkdown();
      }
    });

    // Quick jump / floating bar
    const scrollToMemo = () => {
      if (state.activeSection !== "all" && state.activeSection !== "memo") {
        setActiveSection("memo");
      }
      requestAnimationFrame(() => {
        $("secMemo").scrollIntoView({ behavior: "smooth", block: "start" });
      });
    };
    $("btnQuickObsidian").addEventListener("click", scrollToMemo);
    $("floatMemo").addEventListener("click", scrollToMemo);
    $("floatCopy").addEventListener("click", handleCopyObsidian);
    $("floatObsidian").addEventListener("click", handleOpenObsidianApp);

    // GitHub Cloud Memo Sync
    $("btnPushCloudMemo").addEventListener("click", pushMemoToGitHubVault);
    $("btnPullCloudMemo").addEventListener("click", pullMemoFromGitHubVault);

    // Remote Run Modal
    $("btnRemoteRun").addEventListener("click", openRemoteModal);
    $("btnCloseModal").addEventListener("click", closeRemoteModal);
    $("remoteModal").addEventListener("click", (e) => {
      if (e.target === $("remoteModal")) closeRemoteModal();
    });
    $("inputRepo").addEventListener("input", updateActionsDirectLink);
    $("btnSaveGhSettings").addEventListener("click", saveGhSettings);
    $("btnTriggerWorkflow").addEventListener("click", triggerRemoteWorkflow);

    // Lightbox
    $("btnCloseLightbox").addEventListener("click", closeLightbox);
    $("lightbox").addEventListener("click", (e) => {
      if (e.target === $("lightbox")) closeLightbox();
    });

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeLightbox();
        closeRemoteModal();
      }
    });
    window.addEventListener("resize", () => {
      if (state.chartView === "interactive") {
        clearTimeout(drawAllInteractiveCanvases._t);
        drawAllInteractiveCanvases._t = setTimeout(drawAllInteractiveCanvases, 150);
      }
    });
  }

  initPreferences();
  bindEvents();
  loadManifest();
})();
