let appConfig = null;

const statusEl = document.querySelector("#service-status");
const logsEl = document.querySelector("#logs");
const metadataEl = document.querySelector("#metadata");
const previewEl = document.querySelector("#preview");
const autoStatusEl = document.querySelector("#auto-status");

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(body.detail || response.statusText);
  }
  return response.json();
}

function fillForm(autoState = null) {
  const owm = appConfig.plugins.openweathermap || {};
  const home = appConfig.plugins.home_climate || {};
  const weather = appConfig.plugins.weather || {};
  const auto = appConfig.auto_update || {};
  const interval = Number(auto.interval_seconds || 900);
  const useMinutes = interval >= 60 && interval % 60 === 0;

  document.querySelector("#dashboard-title").value = appConfig.dashboard?.title || "Ink Dashboard";
  document.querySelector("#auto-enabled").checked = auto.enabled === true;
  document.querySelector("#auto-interval").value = useMinutes ? interval / 60 : interval;
  document.querySelector("#auto-unit").value = useMinutes ? "minutes" : "seconds";
  updateIntervalMinimum();
  document.querySelector("#auto-refresh-mode").value = auto.refresh_mode || "full";
  document.querySelector("#auto-rotate").checked = auto.rotate_plugins === true;
  document.querySelector("#auto-start").checked = auto.update_on_start === true;
  renderAutoStatus(autoState);

  document.querySelector("#owm-city").value = owm.city || "";
  document.querySelector("#owm-country").value = owm.country || "";
  document.querySelector("#owm-api-key").value = owm.api_key || "";
  document.querySelector("#owm-enabled").checked = owm.enabled !== false;

  document.querySelector("#home-climate-enabled").checked = home.enabled === true;
  document.querySelector("#ha-base-url").value = home.home_assistant?.base_url || "";
  document.querySelector("#ha-token").value = home.home_assistant?.token || "";
  document.querySelector("#home-rooms").value = JSON.stringify(home.rooms || [], null, 2);

  document.querySelector("#weather-city").value = weather.city || "";
  document.querySelector("#weather-country").value = weather.country || "";
  document.querySelector("#weather-enabled").checked = weather.enabled === true;
  document.querySelector("#partial-limit").value = appConfig.display.partial_refresh_limit || 8;
}

function readForm() {
  const intervalUnit = document.querySelector("#auto-unit").value;
  const rawInterval = Number(document.querySelector("#auto-interval").value || (intervalUnit === "minutes" ? 15 : 900));
  const intervalValue = intervalUnit === "minutes" ? Math.max(1, rawInterval) : Math.max(60, rawInterval);
  const intervalSeconds = intervalUnit === "minutes" ? intervalValue * 60 : intervalValue;
  const rooms = parseRooms();
  const owmCity = document.querySelector("#owm-city").value.trim() || "Sao Paulo";
  const owmCountry = document.querySelector("#owm-country").value.trim() || "BR";
  const owmApiKey = document.querySelector("#owm-api-key").value.trim();

  appConfig.dashboard = {
    ...(appConfig.dashboard || {}),
    title: document.querySelector("#dashboard-title").value.trim() || "Ink Dashboard",
  };
  appConfig.auto_update = {
    ...(appConfig.auto_update || {}),
    enabled: document.querySelector("#auto-enabled").checked,
    interval_seconds: Math.max(30, Math.round(intervalSeconds)),
    refresh_mode: document.querySelector("#auto-refresh-mode").value,
    rotate_plugins: document.querySelector("#auto-rotate").checked,
    update_on_start: document.querySelector("#auto-start").checked,
  };
  appConfig.plugins.openweathermap = {
    ...(appConfig.plugins.openweathermap || {}),
    enabled: document.querySelector("#owm-enabled").checked,
    city: owmCity,
    country: owmCountry,
    api_key: owmApiKey,
    units: "metric",
    lang: "pt_br",
  };
  appConfig.plugins.home_climate = {
    ...(appConfig.plugins.home_climate || {}),
    enabled: document.querySelector("#home-climate-enabled").checked,
    city: owmCity,
    country: owmCountry,
    api_key: owmApiKey,
    units: "metric",
    lang: "pt_br",
    home_assistant: {
      ...(appConfig.plugins.home_climate?.home_assistant || {}),
      base_url: document.querySelector("#ha-base-url").value.trim(),
      token: document.querySelector("#ha-token").value.trim(),
      timeout_seconds: 8,
    },
    rooms,
  };
  appConfig.plugins.weather = {
    ...(appConfig.plugins.weather || {}),
    city: document.querySelector("#weather-city").value.trim() || "Sao Paulo",
    country: document.querySelector("#weather-country").value.trim() || "Brazil",
    enabled: document.querySelector("#weather-enabled").checked,
  };
  appConfig.display.partial_refresh_limit = Number(document.querySelector("#partial-limit").value || 8);
}

function updateIntervalMinimum() {
  const unit = document.querySelector("#auto-unit").value;
  const input = document.querySelector("#auto-interval");
  input.min = unit === "minutes" ? "1" : "60";
  if (unit === "minutes" && Number(input.value || 0) < 1) input.value = "1";
  if (unit === "seconds" && Number(input.value || 0) < 60) input.value = "60";
}

function activateTab(tabId) {
  document.querySelectorAll(".tab-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.dataset.panel === tabId);
  });
}

function parseRooms() {
  const raw = document.querySelector("#home-rooms").value.trim();
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) throw new Error("Use uma lista JSON");
    return parsed.slice(0, 6).map((room) => ({
      name: String(room.name || "Comodo"),
      temperature_entity: String(room.temperature_entity || ""),
      humidity_entity: String(room.humidity_entity || ""),
    }));
  } catch (error) {
    throw new Error(`JSON de comodos invalido: ${error.message}`);
  }
}

function renderAutoStatus(autoState) {
  const auto = appConfig.auto_update || {};
  if (!auto.enabled) {
    autoStatusEl.textContent = "Auto-update desligado.";
    return;
  }

  const parts = [`A cada ${auto.interval_seconds || 900}s`, `modo ${auto.refresh_mode || "full"}`];
  if (auto.rotate_plugins) parts.push("alternando plugins");
  if (autoState?.running) parts.push("rodando agora");
  if (autoState?.next_run_at) parts.push(`proxima: ${new Date(autoState.next_run_at).toLocaleString()}`);
  if (autoState?.last_error) parts.push(`ultimo erro: ${autoState.last_error}`);
  autoStatusEl.textContent = parts.join(" · ");
}

function renderLogs(items) {
  logsEl.innerHTML = "";
  for (const item of items.slice(0, 20)) {
    const li = document.createElement("li");
    li.innerHTML = `<span>${item.at}</span><strong>${item.level}</strong><span>${item.message}</span>`;
    logsEl.appendChild(li);
  }
}

async function refreshStatus() {
  const data = await api("/api/status");
  appConfig = data.config;
  statusEl.textContent = `${data.plugins.length} plugin(s) carregado(s)`;
  fillForm(data.auto_update);
  renderLogs(data.logs);
}

async function saveConfig() {
  readForm();
  const data = await api("/api/config", { method: "PUT", body: JSON.stringify({ config: appConfig }) });
  appConfig = data.config;
  await refreshStatus();
}

async function renderPreview() {
  metadataEl.textContent = "Renderizando...";
  const data = await api("/api/render", { method: "POST", body: "{}" });
  metadataEl.textContent = JSON.stringify(data.metadata, null, 2);
  previewEl.src = `/api/preview?t=${Date.now()}`;
  await refreshStatus();
}

async function updateDisplay() {
  readForm();
  await saveConfig();
  const mode = document.querySelector("#refresh-mode").value;
  metadataEl.textContent = "Atualizando display...";
  const data = await api("/api/display/update", {
    method: "POST",
    body: JSON.stringify({ mode, partial_box: mode === "partial" ? [0, 0, 800, 480] : null }),
  });
  metadataEl.textContent = JSON.stringify(data, null, 2);
  previewEl.src = `/api/preview?t=${Date.now()}`;
  await refreshStatus();
}

document.querySelector("#config-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await saveConfig();
  } catch (error) {
    statusEl.textContent = error.message;
  }
});

document.querySelector("#auto-unit").addEventListener("change", updateIntervalMinimum);

document.querySelectorAll(".tab-button").forEach((button) => {
  button.addEventListener("click", () => activateTab(button.dataset.tab));
});

document.querySelector("#render-btn").addEventListener("click", () => renderPreview().catch((error) => {
  metadataEl.textContent = error.message;
}));

document.querySelector("#update-btn").addEventListener("click", () => updateDisplay().catch((error) => {
  metadataEl.textContent = error.message;
}));

document.querySelector("#clear-btn").addEventListener("click", () => api("/api/display/clear", { method: "POST", body: "{}" }).then(refreshStatus).catch((error) => {
  metadataEl.textContent = error.message;
}));

document.querySelector("#sleep-btn").addEventListener("click", () => api("/api/display/sleep", { method: "POST", body: "{}" }).then(refreshStatus).catch((error) => {
  metadataEl.textContent = error.message;
}));

refreshStatus().catch((error) => {
  statusEl.textContent = error.message;
});
