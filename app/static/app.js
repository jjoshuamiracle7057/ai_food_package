/* MoFPI PackWise AI Frontend Controller */
const state = {
  bootstrap: null,
  role: "msme_startup",
  lang: "en",
  lastResult: null,
};

const I18N = {
  en: {
    appTitle: "MoFPI PackWise AI",
    appSub: "Hybrid Physics-Informed & ML Food Packaging Decision-Support Platform",
    statLoss: "Annual Indian Postharvest Loss (CIPHET / Parl. 2023)",
    statProc: "Current F&V Processing Level (MoFPI)",
    statPhysics: "Deterministic Mass-Transfer & Respiration Core",
    statReg: "Hard Regulatory Filter & CPCB EPR Cat I–IV",
    tabRec: "AI Recommendation Engine",
    tabConv: "Series-Resistance Laminate Builder",
    tabBench: "Scientific Curves & Export",
    tabLib: "Polymers, FSSAI & Indian Suppliers",
    tabFeed: "Field Defect Telemetry (NLP)",
    inputHeading: "Commodity & Distribution Inputs",
    lblCommodity: "Commodity Preset (ICAR / NIFTEM-T Defaults)",
    lblShelfLife: "Target Shelf Life (days)",
    lblStorage: "Storage Chain",
    btnSolve: "Run Hybrid Physics + ML Solver",
  },
  hi: {
    appTitle: "MoFPI पैकवाइज़ AI (PackWise)",
    appSub: "किसानों, FPO, MSME और शोधकर्ताओं के लिए खाद्य पैकेजिंग निर्णय मंच",
    statLoss: "भारत में वार्षिक कटाई-उपरांत नुकसान (CIPHET)",
    statProc: "फल एवं सब्जी प्रसंस्करण स्तर (MoFPI)",
    statPhysics: "GAB, Labuza और श्वसन MAP भौतिकी इंजन",
    statReg: "FSSAI V-2025 और CPCB EPR अनुपालन जांच",
    tabRec: "AI पैकेजिंग सुझाव",
    tabConv: "लैमिनेट बिल्डर",
    tabBench: "वैज्ञानिक ग्राफ़ व निर्यात",
    tabLib: "पॉलिमर, नियम व आपूर्तिकर्ता",
    tabFeed: "फील्ड दोष रिपोर्ट (NLP)",
    inputHeading: "फसल व भंडारण विवरण",
    lblCommodity: "खाद्य उत्पाद चुनें (ICAR डिफ़ॉल्ट)",
    lblShelfLife: "लक्षित शेल्फ लाइफ (दिन)",
    lblStorage: "भंडारण तापमान श्रेणी",
    btnSolve: "AI पैकेजिंग सुझाव प्राप्त करें",
  },
};

function updateOnlineStatus() {
  const el = document.getElementById("connStatus");
  if (navigator.onLine) {
    el.className = "pill pill-online";
    el.textContent = "● Online & Synced";
  } else {
    el.className = "pill pill-offline";
    el.textContent = "● Offline Cache Mode";
  }
}

async function init() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  window.addEventListener("online", updateOnlineStatus);
  window.addEventListener("offline", updateOnlineStatus);
  updateOnlineStatus();

  bindUIEvents();
  await loadBootstrap();
  await runRecommendation();
}

function bindUIEvents() {
  document.getElementById("langToggle").addEventListener("click", () => {
    state.lang = state.lang === "en" ? "hi" : "en";
    const dict = I18N[state.lang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (dict[k]) el.textContent = dict[k];
    });
  });

  document.querySelectorAll(".role-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".role-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.role = btn.dataset.role;
      applyRolePreset(state.role);
    });
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(btn.dataset.tab).classList.add("active");
      if (btn.dataset.tab === "workbenchTab") {
        renderWorkbenchCharts();
      }
    });
  });

  ["wShelf", "wCost", "wSust"].forEach((id) => {
    document.getElementById(id).addEventListener("input", (e) => {
      document.getElementById(`${id}Val`).textContent = `${e.target.value}%`;
    });
  });

  document.getElementById("commoditySelect").addEventListener("change", updateCommodityBanner);
  document.getElementById("recForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await runRecommendation();
  });

  document.getElementById("solveLaminateBtn").addEventListener("click", solveCustomLaminate);
  document.getElementById("exportCsvBtn").addEventListener("click", exportResultsCsv);
  document.getElementById("workbenchCandidateSelect").addEventListener("change", renderWorkbenchCharts);
  document.getElementById("feedbackForm").addEventListener("submit", submitFeedback);
  document.getElementById("closeModalBtn").addEventListener("click", () => {
    document.getElementById("detailModal").classList.remove("open");
  });
}

function applyRolePreset(role) {
  if (role === "farmers_fpo") {
    document.getElementById("commoditySelect").value = "fresh-tomato";
    document.getElementById("batchVolInput").value = 80;
    document.getElementById("packMassInput").value = 1.0;
    document.getElementById("wCost").value = 50;
    document.getElementById("wShelf").value = 35;
    document.getElementById("wSust").value = 15;
    updateCommodityBanner();
  } else if (role === "converter") {
    document.querySelector('[data-tab="converterTab"]').click();
  } else if (role === "researcher_policy") {
    document.getElementById("wSust").value = 45;
    document.getElementById("wShelf").value = 40;
    document.getElementById("wCost").value = 15;
  } else {
    document.getElementById("commoditySelect").value = "roasted-millet-snack";
    document.getElementById("batchVolInput").value = 250;
    document.getElementById("packMassInput").value = 0.25;
    updateCommodityBanner();
  }
  ["wShelf", "wCost", "wSust"].forEach((id) => {
    document.getElementById(`${id}Val`).textContent = `${document.getElementById(id).value}%`;
  });
  runRecommendation();
}

async function loadBootstrap() {
  try {
    const res = await fetch("/api/bootstrap");
    const data = await res.json();
    state.bootstrap = data;
    localStorage.setItem("packwise_bootstrap", JSON.stringify(data));
  } catch (err) {
    const cached = localStorage.getItem("packwise_bootstrap");
    if (cached) state.bootstrap = JSON.parse(cached);
  }
  if (!state.bootstrap) return;

  const sel = document.getElementById("commoditySelect");
  const fbSel = document.getElementById("fbCommodity");
  sel.innerHTML = "";
  fbSel.innerHTML = "";
  state.bootstrap.commodities.forEach((c) => {
    const opt = document.createElement("option");
    opt.value = c.slug;
    opt.textContent = `${c.name} (${c.category})`;
    sel.appendChild(opt);
    fbSel.appendChild(opt.cloneNode(true));
  });
  sel.value = "roasted-millet-snack";
  updateCommodityBanner();

  // Laminate builder selects
  const pList = state.bootstrap.polymers;
  ["lamLayer1", "lamLayer2", "lamLayer3"].forEach((id, idx) => {
    const el = document.getElementById(id);
    el.innerHTML = idx === 1 ? '<option value="">-- None (2-Layer) --</option>' : "";
    pList.forEach((p) => {
      const o = document.createElement("option");
      o.value = p.code;
      o.textContent = `${p.name} [OTR ${p.otr_cc_m2_day} | WVTR ${p.wvtr_g_m2_day}]`;
      el.appendChild(o);
    });
  });
  document.getElementById("lamLayer1").value = "BOPET_12";
  document.getElementById("lamLayer2").value = "MET_PET_12";
  document.getElementById("lamLayer3").value = "LDPE_50";

  renderLibraryTab();
  renderFeedbackTab();
}

function updateCommodityBanner() {
  const slug = document.getElementById("commoditySelect").value;
  const c = state.bootstrap?.commodities.find((x) => x.slug === slug);
  if (!c) return;
  document.getElementById("shelfLifeInput").value = c.default_shelf_life_days;
  document.getElementById("packMassInput").value = c.default_pack_mass_kg;
  const modeStr = c.is_respiring
    ? `Respiring Produce (${c.respiration_class}) • Resp 10°C: ${c.resp_rate_10c_mg_kg_h} / 20°C: ${c.resp_rate_20c_mg_kg_h} mg CO2/kg/h • Target MAP: ${c.target_o2_pct}% O2 / ${c.target_co2_pct}% CO2`
    : `Moisture/Oxidation Model • a_w: ${c.initial_aw} → ${c.critical_aw} • Fat: ${c.fat_percent}% • pH: ${c.ph}`;
  document.getElementById("commodityMeta").innerHTML = `<strong>${c.fssai_schedule_iv_group}</strong><br>${modeStr}<br><em>India Postharvest Loss: ${c.postharvest_loss_pct_india}% • ${c.calibration_source}</em>`;
}

async function runRecommendation() {
  const btn = document.getElementById("runSolverBtn");
  btn.textContent = "Solving Biophysics & ML...";
  btn.disabled = true;

  const numOrNull = (id) => {
    const v = document.getElementById(id).value;
    return v === "" ? null : Number(v);
  };

  const payload = {
    stakeholder_role: state.role,
    commodity_slug: document.getElementById("commoditySelect").value,
    desired_shelf_life_days: Number(document.getElementById("shelfLifeInput").value),
    storage_mode: document.getElementById("storageModeSelect").value,
    pack_mass_kg: Number(document.getElementById("packMassInput").value),
    package_surface_area_m2: Number(document.getElementById("surfaceAreaInput").value),
    batch_volume_kg: Number(document.getElementById("batchVolInput").value),
    transport_stress: document.getElementById("transportSelect").value,
    storage_temp_c: numOrNull("tempOverride"),
    external_rh_pct: numOrNull("rhOverride"),
    initial_aw: numOrNull("awInitOverride"),
    critical_aw: numOrNull("awCritOverride"),
    ph: numOrNull("phOverride"),
    fat_percent: numOrNull("fatOverride"),
    respiration_rate_mg_co2_kg_h: numOrNull("respOverride"),
    perforation_diameter_um: Number(document.getElementById("perfDiaInput").value || 100),
    weight_shelf_life: Number(document.getElementById("wShelf").value) / 100.0,
    weight_cost: Number(document.getElementById("wCost").value) / 100.0,
    weight_sustainability: Number(document.getElementById("wSust").value) / 100.0,
    brand_epr_id: document.getElementById("eprIdInput").value || "CPCB-PIBO-MH-2025-00418",
  };

  try {
    const res = await fetch("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    state.lastResult = data;
    localStorage.setItem("packwise_last_result", JSON.stringify(data));
    renderRecommendations(data);
  } catch (err) {
    const cached = localStorage.getItem("packwise_last_result");
    if (cached) {
      state.lastResult = JSON.parse(cached);
      renderRecommendations(state.lastResult);
    }
  } finally {
    btn.textContent = I18N[state.lang].btnSolve;
    btn.disabled = false;
  }
}

function renderRecommendations(data) {
  const list = document.getElementById("recommendationsList");
  const cond = data.operating_conditions;
  const compliantCount = data.recommendations.filter((r) => r.regulatory.is_compliant).length;
  document.getElementById("resultsSummary").textContent =
    `${data.commodity.name} • ${cond.climate_note} (${cond.storage_temp_c}°C, ${cond.external_rh_pct}% RH) • ${compliantCount} FSSAI-compliant structures ranked`;

  list.innerHTML = "";
  const wbSel = document.getElementById("workbenchCandidateSelect");
  wbSel.innerHTML = "";

  data.recommendations.forEach((rec, idx) => {
    if (rec.regulatory.is_compliant) {
      const opt = document.createElement("option");
      opt.value = rec.code;
      opt.textContent = `#${idx + 1} ${rec.name}`;
      wbSel.appendChild(opt);
    }

    const card = document.createElement("article");
    card.className = `rec-card ${!rec.regulatory.is_compliant ? "blocked" : rec.is_pareto_optimal ? "pareto" : ""}`;

    const p = rec.physics;
    const ml = rec.ml_prediction;
    const eco = rec.economics;
    const sus = rec.sustainability;
    const reg = rec.regulatory;
    const lp = rec.laminate_properties;

    const physicsLine = data.commodity.is_respiring
      ? `<div class="metric-cell"><span>MAP Perforations (${p.perforation_diameter_um} µm)</span><strong>N = ${p.recommended_perforations_n}${p.recommended_pore_spacing_cm ? ` (~${p.recommended_pore_spacing_cm} cm grid)` : ""}</strong></div>
         <div class="metric-cell"><span>Steady-State Gas</span><strong>${p.steady_state_o2_pct}% O2 / ${p.steady_state_co2_pct}% CO2</strong></div>
         <div class="metric-cell"><span>Vital Heat / Resp</span><strong>${p.respiration_rate_at_storage_mg_co2_kg_h} mg/kg·h (${p.vital_heat_kcal_mt_day} kcal/MT·d)</strong></div>`
      : `<div class="metric-cell"><span>Composite Barrier</span><strong>OTR ${lp.otr_std_cc_m2_day} | WVTR ${lp.wvtr_std_g_m2_day}</strong></div>
         <div class="metric-cell"><span>Max Required Ceiling</span><strong>OTR ≤${p.otr_max_allowed_cc_m2_day} | WVTR ≤${p.wvtr_max_allowed_g_m2_day}</strong></div>
         <div class="metric-cell"><span>Limiting Mode</span><strong>${p.limiting_degradation_mode.replace(/_/g, " ")}</strong></div>`;

    card.innerHTML = `
      <div class="rec-top">
        <div>
          <h3 class="rec-title">${reg.is_compliant ? `#${idx + 1} ` : "⛔ "}${rec.name}</h3>
          <div class="rec-sub">${rec.structure_label} • Thickness: ${lp.total_thickness_um} µm • Seal: ${lp.seal_temp_c}</div>
          <div class="badges">
            ${reg.is_compliant ? '<span class="badge badge-green">FSSAI Compliant</span>' : '<span class="badge badge-red">FSSAI Blocked</span>'}
            ${rec.is_pareto_optimal ? '<span class="badge badge-blue">Pareto-Optimal</span>' : ""}
            <span class="badge ${reg.cpcb_epr_category === "Category III" ? "badge-amber" : "badge-green"}">CPCB ${reg.cpcb_epr_category}</span>
            <span class="badge badge-blue">Score: ${rec.scores.composite_score}/100</span>
          </div>
        </div>
        <div style="text-align:right;">
          <div style="font-size:20px; font-weight:800; color:var(--primary);">₹${eco.effective_unit_cost_inr.toFixed(2)}<span style="font-size:12px; font-weight:500; color:var(--muted);">/pack</span></div>
          <div style="font-size:11px; color:var(--muted);">${eco.procurement_mode}</div>
        </div>
      </div>

      <div class="metrics-grid">
        <div class="metric-cell">
          <span>ML Predicted Shelf Life</span>
          <strong>${ml.ml_expected_days} days (${ml.confidence_low_days}–${ml.confidence_high_days}d)</strong>
        </div>
        ${physicsLine}
        <div class="metric-cell">
          <span>Net System Carbon</span>
          <strong>${sus.net_system_carbon_co2e_g} g CO2e (EPR ${sus.epr_sustainability_score}/100)</strong>
        </div>
        <div class="metric-cell">
          <span>Transport / Seal Risk</span>
          <strong>${ml.mechanical_transport_risk.split(" ")[0]}</strong>
        </div>
      </div>

      ${reg.hard_blocks.map((b) => `<div class="alert-box alert-danger">${b}</div>`).join("")}
      ${eco.moq_alert ? `<div class="alert-box alert-warn"><strong>MOQ Alert:</strong> ${eco.moq_alert}</div>` : ""}
      ${p.co2_scavenger_sachet_g > 0 ? `<div class="alert-box alert-warn"><strong>CO2 Scavenger Needed:</strong> Add ${p.co2_scavenger_sachet_g} g Ca(OH)2 sachet to prevent CO2 injury.</div>` : ""}
      ${reg.warnings.slice(0, 2).map((w) => `<div class="alert-box alert-info">${w}</div>`).join("")}

      <div class="rec-actions">
        <button class="btn-secondary qr-btn" type="button">📱 PWM 2025 QR &amp; Digital Link</button>
        <button class="btn-secondary audit-btn" type="button">📋 FSSAI IS 9845 &amp; Suppliers (${rec.suppliers.length})</button>
      </div>
    `;

    card.querySelector(".qr-btn").addEventListener("click", () => openQrModal(rec));
    card.querySelector(".audit-btn").addEventListener("click", () => openAuditModal(rec));
    list.appendChild(card);
  });

  renderWorkbenchCharts();
}

function openQrModal(rec) {
  document.getElementById("modalTitle").textContent = `PWM 2025 QR Traceability — ${rec.name}`;
  document.getElementById("modalBody").innerHTML = `
    <div class="qr-preview">
      <img src="${rec.qr_traceability.qr_image_data_uri}" alt="PWM 2025 QR Code" />
      <div style="flex:1; min-width:220px;">
        <p style="margin-top:0; font-size:13px;">Compliant with <strong>Plastic Waste Management (Amendment) Rules, 2025</strong> (effective July 1, 2025).</p>
        <p style="font-size:12px; color:var(--muted);">IS 14534 Code: <strong>${rec.regulatory.is_14534_code}</strong><br>CPCB Category: <strong>${rec.regulatory.cpcb_epr_category}</strong></p>
      </div>
    </div>
    <h4>Digital Link JSON Payload</h4>
    <pre class="json-box">${JSON.stringify(JSON.parse(rec.qr_traceability.payload_json), null, 2)}</pre>
  `;
  document.getElementById("detailModal").classList.add("open");
}

function openAuditModal(rec) {
  document.getElementById("modalTitle").textContent = `FSSAI Audit & Indian Suppliers — ${rec.name}`;
  const supHtml = rec.suppliers.length
    ? rec.suppliers.map((s) => `<li><strong>${s.supplier_name}</strong> (${s.city_state}) — MOQ ${s.min_moq_kg} kg • ${s.price_band_inr_kg}${s.stock_price_band_inr_pc ? ` • Stock: ${s.stock_price_band_inr_pc}` : ""}</li>`).join("")
    : "<li>Custom converter sourcing required.</li>";

  document.getElementById("modalBody").innerHTML = `
    <h4>FSSAI IS 9845 &amp; BIS Checklist</h4>
    <ul style="font-size:13px;">${rec.regulatory.audit_checklist.map((a) => `<li>${a}</li>`).join("")}</ul>
    <div class="alert-box alert-warn">${rec.regulatory.datasheet_verification_notice}</div>
    <h4 style="margin-top:14px;">BIS/FSSAI-Certified Converters</h4>
    <ul style="font-size:13px;">${supHtml}</ul>
    <p style="font-size:12px; color:var(--muted);">${rec.economics.cost_disclaimer}</p>
  `;
  document.getElementById("detailModal").classList.add("open");
}

async function solveCustomLaminate() {
  const layers = [
    document.getElementById("lamLayer1").value,
    document.getElementById("lamLayer2").value,
    document.getElementById("lamLayer3").value,
  ].filter(Boolean);

  const res = await fetch("/api/laminate/solve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      layer_codes: layers,
      storage_temp_c: Number(document.getElementById("lamTemp").value),
      external_rh_pct: Number(document.getElementById("lamRh").value),
      food_ph: Number(document.getElementById("lamPh").value),
      thermal_process: document.getElementById("lamThermal").value,
    }),
  });
  const d = await res.json();
  const p = d.properties;
  document.getElementById("laminateResultCard").innerHTML = `
    <h3>Stack: ${d.stack_label}</h3>
    <div class="badges" style="margin-bottom:10px;">
      <span class="badge badge-blue">CPCB ${d.cpcb_epr_category}</span>
      <span class="badge badge-green">Thickness ${p.total_thickness_um} µm</span>
      <span class="badge ${p.heat_sealable ? "badge-green" : "badge-red"}">${p.heat_sealable ? `Sealable (${p.seal_temp_c})` : "Not Heat-Sealable"}</span>
    </div>
    <div class="metrics-grid">
      <div class="metric-cell"><span>Standard OTR (23°C)</span><strong>${p.otr_std_cc_m2_day} cc/m²/d</strong></div>
      <div class="metric-cell"><span>Standard WVTR (38°C)</span><strong>${p.wvtr_std_g_m2_day} g/m²/d</strong></div>
      <div class="metric-cell"><span>Storage OTR / WVTR</span><strong>${p.otr_at_storage_cc_m2_day} / ${p.wvtr_at_storage_g_m2_day}</strong></div>
      <div class="metric-cell"><span>CO2 / N2 TR (Scaled)</span><strong>${p.co2_tr_std_cc_m2_day} / ${p.n2_tr_std_cc_m2_day}</strong></div>
      <div class="metric-cell"><span>Tensile / Elongation</span><strong>${p.peak_tensile_mpa} MPa / ${p.min_elongation_pct}%</strong></div>
      <div class="metric-cell"><span>Est. Converter Cost</span><strong>₹${d.estimated_converter_cost_inr_kg}/kg (₹${d.estimated_unit_cost_inr}/pack)</strong></div>
    </div>
    ${d.warnings.map((w) => `<div class="alert-box alert-danger">${w}</div>`).join("")}
  `;
}

function renderWorkbenchCharts() {
  if (!state.lastResult) return;
  const code = document.getElementById("workbenchCandidateSelect").value;
  const rec = state.lastResult.recommendations.find((r) => r.code === code) || state.lastResult.recommendations[0];
  if (!rec) return;

  const c1 = document.getElementById("chartPrimary");
  const c2 = document.getElementById("chartSecondary");

  if (state.lastResult.commodity.is_respiring) {
    document.getElementById("chart1Title").textContent = "48h MAP Headspace Equilibration (O2% & CO2%)";
    document.getElementById("chart2Title").textContent = "Net System Carbon Breakdown (g CO2e / pack)";
    const pts = rec.physics.equilibration_48h_curve || [];
    drawLineChart(c1, pts.map((p) => p.hour), [
      { label: "O2 %", color: "#0f5132", values: pts.map((p) => p.o2_pct) },
      { label: "CO2 %", color: "#d97706", values: pts.map((p) => p.co2_pct) },
    ], "Hours", "Gas %");
    drawBarChart(c2, [
      { label: "Embodied Pack", val: rec.sustainability.embodied_pack_co2e_g, color: "#1d4ed8" },
      { label: "Food-Loss Delta", val: rec.sustainability.avoided_or_added_food_loss_co2e_g, color: rec.sustainability.avoided_or_added_food_loss_co2e_g <= 0 ? "#198754" : "#b91c1c" },
      { label: "Net Carbon", val: rec.sustainability.net_system_carbon_co2e_g, color: "#0f172a" },
    ]);
  } else {
    document.getElementById("chart1Title").textContent = "GAB Moisture Sorption Isotherm (g/g dry solid vs a_w)";
    document.getElementById("chart2Title").textContent = "Arrhenius Shelf-Life Decay Curve (15°C – 45°C)";
    const gab = rec.physics.gab_isotherm || [];
    const arr = rec.physics.arrhenius_decay_curve || [];
    drawLineChart(c1, gab.map((p) => p.aw), [
      { label: "Equilibrium Moisture (g/g)", color: "#0f5132", values: gab.map((p) => p.moisture_db) },
    ], "Water Activity (aw)", "M (g/g)");
    drawLineChart(c2, arr.map((p) => p.temp_c), [
      { label: "Shelf Life (Days)", color: "#d97706", values: arr.map((p) => p.predicted_days) },
    ], "Storage Temp (°C)", "Days");
  }
}

function drawLineChart(canvas, xVals, series, xLabel, yLabel) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (!xVals.length) return;

  const pad = { l: 52, r: 20, t: 24, b: 36 };
  const allY = series.flatMap((s) => s.values);
  const minY = Math.min(0, ...allY);
  const maxY = Math.max(...allY, 1e-3) * 1.1;
  const minX = Math.min(...xVals), maxX = Math.max(...xVals);

  ctx.strokeStyle = "#e2e8f0";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.t + ((h - pad.t - pad.b) * i) / 4;
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();
    const val = maxY - ((maxY - minY) * i) / 4;
    ctx.fillStyle = "#64748b";
    ctx.font = "11px sans-serif";
    ctx.fillText(val.toFixed(val < 1 ? 2 : 0), 6, y + 4);
  }

  series.forEach((s, si) => {
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    s.values.forEach((yv, i) => {
      const px = pad.l + ((xVals[i] - minX) / Math.max(maxX - minX, 1e-6)) * (w - pad.l - pad.r);
      const py = pad.t + (1 - (yv - minY) / Math.max(maxY - minY, 1e-6)) * (h - pad.t - pad.b);
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    });
    ctx.stroke();
    ctx.fillStyle = s.color;
    ctx.font = "bold 11px sans-serif";
    ctx.fillText(`● ${s.label}`, pad.l + si * 110, 14);
  });

  ctx.fillStyle = "#475569";
  ctx.font = "11px sans-serif";
  ctx.fillText(`${xLabel}: ${minX} → ${maxX}`, w / 2 - 40, h - 10);
}

function drawBarChart(canvas, bars) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  const pad = { l: 55, r: 20, t: 26, b: 38 };
  const maxAbs = Math.max(...bars.map((b) => Math.abs(b.val)), 10);
  const zeroY = h / 2;

  ctx.strokeStyle = "#94a3b8";
  ctx.beginPath(); ctx.moveTo(pad.l, zeroY); ctx.lineTo(w - pad.r, zeroY); ctx.stroke();

  const bw = (w - pad.l - pad.r) / (bars.length * 2);
  bars.forEach((b, i) => {
    const x = pad.l + bw * (i * 2 + 0.5);
    const barH = (b.val / maxAbs) * ((h - pad.t - pad.b) / 2.2);
    ctx.fillStyle = b.color;
    if (barH >= 0) ctx.fillRect(x, zeroY - barH, bw, barH);
    else ctx.fillRect(x, zeroY, bw, -barH);
    ctx.fillStyle = "#0f172a";
    ctx.font = "bold 11px sans-serif";
    ctx.fillText(`${b.val}g`, x, barH >= 0 ? zeroY - barH - 6 : zeroY - barH + 14);
    ctx.fillStyle = "#475569";
    ctx.fillText(b.label, x - 6, h - 12);
  });
}

function exportResultsCsv() {
  if (!state.lastResult) return;
  const rows = [
    ["Rank", "Code", "Structure", "Compliant", "EPR_Category", "ML_Days", "Unit_Cost_INR", "Composite_Score", "Net_Carbon_g"],
    ...state.lastResult.recommendations.map((r, i) => [
      i + 1,
      r.code,
      `"${r.structure_label}"`,
      r.regulatory.is_compliant,
      r.regulatory.cpcb_epr_category,
      r.ml_prediction.ml_expected_days,
      r.economics.effective_unit_cost_inr,
      r.scores.composite_score,
      r.sustainability.net_system_carbon_co2e_g,
    ]),
  ];
  const blob = new Blob([rows.map((r) => r.join(",")).join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `packwise_${state.lastResult.commodity.slug}.csv`;
  a.click();
}

function renderLibraryTab() {
  const b = state.bootstrap;
  const tbl = document.getElementById("polymersTable");
  tbl.innerHTML = `
    <thead><tr><th>Layer</th><th>EPR</th><th>OTR (cc/m²/d)</th><th>WVTR (g/m²/d)</th><th>Tensile (MPa)</th><th>LCA (kg CO2e/kg)</th><th>Rate (₹/kg)</th></tr></thead>
    <tbody>
      ${b.polymers.map((p) => `<tr><td><strong>${p.name}</strong><br><small>${p.is_food_grade_standard}</small></td><td>${p.cpcb_epr_category}</td><td>${p.otr_cc_m2_day}</td><td>${p.wvtr_g_m2_day}</td><td>${p.tensile_mpa}</td><td>${p.lca_virgin_kg_co2e_kg}</td><td>₹${p.cost_inr_per_kg}</td></tr>`).join("")}
    </tbody>`;
  document.getElementById("rulesList").innerHTML = b.regulatory_rules
    .map((r) => `<div style="margin-bottom:10px;"><strong>${r.authority}: ${r.title}</strong><br><span style="font-size:13px; color:var(--muted);">${r.threshold_summary}</span><br><small>${r.citation}</small></div>`)
    .join("");
  document.getElementById("suppliersList").innerHTML = b.suppliers
    .map((s) => `<div style="margin-bottom:10px;"><strong>${s.supplier_name}</strong> (${s.city_state})<br><span style="font-size:13px; color:var(--muted);">MOQ: ${s.min_moq_kg} kg • ${s.price_band_inr_kg}${s.stock_price_band_inr_pc ? ` • Stock: ${s.stock_price_band_inr_pc}` : ""}</span></div>`)
    .join("");
}

async function renderFeedbackTab() {
  const res = await fetch("/api/feedback");
  const data = await res.json();
  document.getElementById("feedbackSummary").innerHTML = Object.entries(data.failure_mode_summary)
    .map(([k, v]) => `<span class="badge badge-amber" style="margin-right:6px;">${k.replace(/_/g, " ")}: ${v}</span>`)
    .join("");
  document.getElementById("feedbackList").innerHTML = data.reports
    .map((r) => `<div class="alert-box alert-info" style="margin-bottom:8px;"><strong>${r.commodity_slug}</strong> [${r.structure_code}] → <em>${r.detected_mode}</em> (${r.sentiment_score})<br>${r.defect_text}</div>`)
    .join("");
}

async function submitFeedback(e) {
  e.preventDefault();
  await fetch("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      commodity_slug: document.getElementById("fbCommodity").value,
      structure_code: document.getElementById("fbStructure").value,
      defect_text: document.getElementById("fbText").value,
    }),
  });
  document.getElementById("fbText").value = "";
  await renderFeedbackTab();
}

window.addEventListener("DOMContentLoaded", init);
