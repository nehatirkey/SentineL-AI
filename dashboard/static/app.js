let activeCategoryFilter = "ALL";

async function fetchJSON(url, options = {}) {
  const res = await fetch(url, options);
  return res.json();
}

function categoryBadge(category) {
  if (category === "WEAPON" || category === "CRITICAL") return "badge-weapon";
  if (category === "DANGER" || category === "HIGH") return "badge-danger";
  if (category === "SUSPICIOUS" || category === "MEDIUM") return "badge-warn";
  return "badge-ok";
}

function renderCameras(cameras) {
  const grid = document.getElementById("camera-grid");
  const existing = grid.dataset.initialized === "1";

  if (!existing) {
    grid.innerHTML = "";
    Object.values(cameras).forEach((cam) => {
      const card = document.createElement("div");
      card.className = "camera-card";
      card.id = `card-${cam.cam_id}`;
      card.innerHTML = `
        <img src="/video_feed/${cam.cam_id}" alt="${cam.cam_id} stream" />
        <div class="camera-meta">
          <div>
            <strong>${cam.cam_id}</strong> &middot; ${cam.name}<br/>
            <span class="hint">${cam.location}</span>
          </div>
          <span id="badge-${cam.cam_id}" class="badge badge-off">Loading</span>
        </div>
      `;
      grid.appendChild(card);
    });
    grid.dataset.initialized = "1";
  }

  Object.values(cameras).forEach((cam) => {
    const badge = document.getElementById(`badge-${cam.cam_id}`);
    if (!badge) return;
    if (cam.tamper_detected) {
      badge.className = "badge badge-danger";
      badge.textContent = "TAMPER";
    } else if (cam.connected) {
      badge.className = "badge badge-ok";
      badge.textContent = "LIVE";
    } else if (cam.enabled) {
      badge.className = "badge badge-warn";
      badge.textContent = "CONNECTING";
    } else {
      badge.className = "badge badge-off";
      badge.textContent = "STANDBY";
    }
  });
}

function drawCategoryBarChart(counts) {
  const canvas = document.getElementById("category-chart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const items = [
    { label: "Weapons", value: counts.WEAPON || 0, color: "#ef4444" },
    { label: "Danger", value: counts.DANGER || 0, color: "#f97316" },
    { label: "Suspicious", value: counts.SUSPICIOUS || 0, color: "#f59e0b" },
  ];

  const maxVal = Math.max(5, ...items.map((i) => i.value));
  const padLeft = 36;
  const padBottom = 28;
  const padTop = 18;
  const plotH = h - padBottom - padTop;
  const slotW = (w - padLeft - 16) / items.length;
  const barW = Math.min(58, slotW * 0.55);

  ctx.strokeStyle = "#334155";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(padLeft, padTop);
  ctx.lineTo(padLeft, h - padBottom);
  ctx.lineTo(w - 10, h - padBottom);
  ctx.stroke();

  ctx.font = "12px Segoe UI, sans-serif";
  items.forEach((item, idx) => {
    const x = padLeft + idx * slotW + (slotW - barW) / 2;
    const barH = (item.value / maxVal) * plotH;
    const y = h - padBottom - barH;

    ctx.fillStyle = item.color;
    ctx.fillRect(x, y, barW, barH);

    ctx.fillStyle = "#f8fafc";
    ctx.textAlign = "center";
    ctx.fillText(String(item.value), x + barW / 2, Math.max(12, y - 5));

    ctx.fillStyle = "#94a3b8";
    ctx.fillText(item.label, x + barW / 2, h - 8);
  });
}

function drawTimelineChart(timeline) {
  const canvas = document.getElementById("timeline-chart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const padLeft = 34;
  const padRight = 14;
  const padTop = 18;
  const padBottom = 28;
  const plotW = w - padLeft - padRight;
  const plotH = h - padTop - padBottom;

  ctx.strokeStyle = "#334155";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(padLeft, padTop);
  ctx.lineTo(padLeft, h - padBottom);
  ctx.lineTo(w - padRight, h - padBottom);
  ctx.stroke();

  if (!timeline || !timeline.length) {
    ctx.fillStyle = "#94a3b8";
    ctx.font = "12px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Waiting for detection events...", w / 2, h / 2);
    return;
  }

  const maxY = Math.max(
    4,
    ...timeline.map((p) => Math.max(p.WEAPON || 0, p.DANGER || 0, p.SUSPICIOUS || 0))
  );

  const series = [
    { key: "WEAPON", color: "#ef4444" },
    { key: "DANGER", color: "#f97316" },
    { key: "SUSPICIOUS", color: "#f59e0b" },
  ];

  series.forEach(({ key, color }) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    timeline.forEach((pt, idx) => {
      const x =
        timeline.length === 1
          ? padLeft + plotW / 2
          : padLeft + (idx / (timeline.length - 1)) * plotW;
      const y = h - padBottom - ((pt[key] || 0) / maxY) * plotH;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  });

  ctx.fillStyle = "#94a3b8";
  ctx.font = "10px Segoe UI, sans-serif";
  ctx.textAlign = "center";
  const step = Math.max(1, Math.ceil(timeline.length / 4));
  timeline.forEach((pt, idx) => {
    if (idx % step === 0 || idx === timeline.length - 1) {
      const x =
        timeline.length === 1
          ? padLeft + plotW / 2
          : padLeft + (idx / (timeline.length - 1)) * plotW;
      ctx.fillText(pt.time, x, h - 8);
    }
  });
}

function renderWatchList(elementId, items, badgeClass) {
  const ul = document.getElementById(elementId);
  if (!items || !items.length) {
    ul.innerHTML = `<li class="hint">None recorded</li>`;
    return;
  }
  ul.innerHTML = items
    .map(
      (item) =>
        `<li><span>${item.name}</span><span class="badge ${badgeClass}">${item.count}</span></li>`
    )
    .join("");
}

function renderDetectionsTable(detections) {
  const tbody = document.getElementById("detections-body");
  if (!detections.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty">No matching detections recorded yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = detections
    .map((det) => {
      const sensors = (det.supporting_sensors || []).join(", ") || "None";
      const timeStr = (det.timestamp || "").replace("T", " ").slice(0, 19);
      const confPct = `${Math.round((det.confidence || 0) * 100)}%`;
      return `
        <tr>
          <td><code>${det.detection_id}</code></td>
          <td>${timeStr}</td>
          <td>${det.cam_id}</td>
          <td><span class="badge ${categoryBadge(det.category)}">${det.category}</span></td>
          <td><strong>${det.object_name}</strong></td>
          <td>${det.event_type}</td>
          <td>${confPct}</td>
          <td>${sensors}</td>
        </tr>
      `;
    })
    .join("");
}

function renderSensors(sensors) {
  const container = document.getElementById("sensor-status");
  const cam01 = sensors["CAM-01"] || {};
  const entries = Object.entries(cam01);
  if (!entries.length) {
    container.innerHTML = `<span class="hint">No sensor events received yet.</span>`;
    return;
  }
  container.innerHTML = entries
    .map(([name, info]) => {
      const cls = info.active ? "badge-danger" : "badge-off";
      const label = info.active ? "ACTIVE" : "CLEAR";
      return `<span class="badge ${cls}">${name.toUpperCase()}: ${label}</span>`;
    })
    .join("");
}

function renderAlerts(incidents) {
  const tbody = document.getElementById("alerts-body");
  if (!incidents.length) {
    tbody.innerHTML = `<tr><td colspan="9" class="empty">No verified incidents recorded yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = incidents
    .map((inc) => {
      const sensors = (inc.supporting_sensors || []).join(", ") || "None";
      const timeStr = (inc.timestamp || "").replace("T", " ").slice(0, 19);
      return `
        <tr>
          <td><code>${inc.incident_id}</code></td>
          <td>${timeStr}</td>
          <td>${inc.cam_id}</td>
          <td>${inc.event_type}</td>
          <td><span class="badge ${categoryBadge(inc.severity)}">${inc.severity}</span></td>
          <td>${sensors}</td>
          <td>${inc.summary}</td>
          <td><span class="badge badge-off">${inc.status}</span></td>
          <td>
            <button class="btn btn-sm" onclick="updateAlert('${inc.incident_id}', 'acknowledge')">Ack</button>
            <button class="btn btn-sm btn-secondary" onclick="updateAlert('${inc.incident_id}', 'resolve')">Resolve</button>
          </td>
        </tr>
      `;
    })
    .join("");
}

function setCategoryFilter(category, btnEl) {
  activeCategoryFilter = category;
  document.querySelectorAll(".filter-tabs .btn").forEach((b) => {
    b.classList.remove("active-tab");
    b.classList.add("btn-secondary");
  });
  if (btnEl) {
    btnEl.classList.add("active-tab");
    btnEl.classList.remove("btn-secondary");
  }
  refreshDetections();
}

async function refreshStatus() {
  try {
    const data = await fetchJSON("/api/status");
    document.getElementById("pill-detector").textContent = `AI: ${data.detector_mode}`;
    document.getElementById("pill-db").textContent = `DB: ${data.database_mode}`;
    document.getElementById("pill-sensors").textContent = `Sensors: ${data.sensor_mode}`;
    document.getElementById("db-mode-note").textContent =
      data.database_mode === "MONGODB"
        ? "MongoDB connected (live persistence)"
        : "JSON fallback active (start MongoDB service for DB persistence)";
    renderCameras(data.cameras);
    renderSensors(data.sensors);
  } catch (err) {
    console.error("Status refresh failed:", err);
  }
}

async function refreshAnalytics() {
  try {
    const data = await fetchJSON("/api/analytics");
    const counts = data.counts || {};
    document.getElementById("kpi-weapon").textContent = counts.WEAPON || 0;
    document.getElementById("kpi-danger").textContent = counts.DANGER || 0;
    document.getElementById("kpi-suspicious").textContent = counts.SUSPICIOUS || 0;

    drawCategoryBarChart(counts);
    drawTimelineChart(data.timeline || []);
    renderWatchList("list-weapons", data.weapons_list, "badge-weapon");
    renderWatchList("list-danger", data.danger_list, "badge-danger");
    renderWatchList("list-suspicious", data.suspicious_list, "badge-warn");
  } catch (err) {
    console.error("Analytics refresh failed:", err);
  }
}

async function refreshDetections() {
  try {
    const data = await fetchJSON(`/api/detections?category=${activeCategoryFilter}&limit=80`);
    renderDetectionsTable(data.detections || []);
  } catch (err) {
    console.error("Detections refresh failed:", err);
  }
}

async function refreshAlerts() {
  try {
    const data = await fetchJSON("/api/alerts");
    renderAlerts(data.incidents || []);
  } catch (err) {
    console.error("Alert refresh failed:", err);
  }
}

async function updateAlert(incidentId, action) {
  await fetchJSON(`/api/alerts/${incidentId}/${action}`, { method: "POST" });
  refreshAlerts();
}

async function triggerSensor(camId, sensor, active) {
  await fetchJSON("/api/sensors/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cam_id: camId, sensor, active }),
  });
  refreshStatus();
}

async function clearSensors(camId) {
  const list = ["pir", "door_magnetic", "metal_detector", "ir_passage", "camera_tamper"];
  await Promise.all(list.map((s) => triggerSensor(camId, s, false)));
}

function refreshAll() {
  refreshStatus();
  refreshAnalytics();
  refreshDetections();
  refreshAlerts();
}

refreshAll();
setInterval(refreshStatus, 2000);
setInterval(refreshAnalytics, 2000);
setInterval(refreshDetections, 2500);
setInterval(refreshAlerts, 4000);
