/*
 * RainToday card for Home Assistant
 * https://github.com/cldt-fr/home-assistant-raintoday
 *
 * Minute-by-minute rain nowcast, radar and forecast in a single card.
 * Vanilla web component, no build step, no dependencies.
 */

const CARD_VERSION = "0.5.0";

const I18N = {
  en: {
    no_rain: "No rain in the next hour",
    dry_until: "Dry at least until {time}",
    rain_in: "Rain in {min} min",
    rain_now: "Raining now",
    rain_soon: "Rain starting",
    until: "Until about {time}",
    for_hour: "For at least the next hour",
    peak: "{level} peak around {time}",
    unavailable: "Nowcast unavailable",
    check_entity: "Check the entity {entity}",
    updated: "Radar {time}",
    now: "Now",
    none: "Dry",
    light: "Light",
    moderate: "Moderate",
    heavy: "Heavy",
    radar: "Radar",
    hide_radar: "Hide radar",
    forecast: "Forecast",
    today: "Today",
    minutes: "min",
    // editor
    entity: "Precipitation intensity sensor",
    name: "Name (optional)",
    camera: "Radar camera (auto-detected)",
    weather: "Weather entity (auto-detected)",
    show_radar: "Show radar",
    radar_open: "Radar expanded by default",
    forecast_days: "Forecast days",
    play: "Play",
    pause: "Pause",
    observed: "Observed",
    predicted: "Forecast",
    map_unavailable: "Interactive map unavailable",
  },
  fr: {
    no_rain: "Pas de pluie dans l'heure",
    dry_until: "Au sec au moins jusqu'à {time}",
    rain_in: "Pluie dans {min} min",
    rain_now: "Il pleut",
    rain_soon: "La pluie arrive",
    until: "Jusqu'à {time} environ",
    for_hour: "Pour au moins une heure",
    peak: "Pic {level} vers {time}",
    unavailable: "Prévision indisponible",
    check_entity: "Vérifiez l'entité {entity}",
    updated: "Radar {time}",
    now: "Maint.",
    none: "Sec",
    light: "faible",
    moderate: "modéré",
    heavy: "fort",
    radar: "Radar",
    hide_radar: "Masquer le radar",
    forecast: "Prévisions",
    today: "Auj.",
    minutes: "min",
    entity: "Capteur d'intensité des précipitations",
    name: "Nom (facultatif)",
    camera: "Caméra radar (détectée automatiquement)",
    weather: "Entité météo (détectée automatiquement)",
    show_radar: "Afficher le radar",
    radar_open: "Radar déplié par défaut",
    forecast_days: "Jours de prévision",
    play: "Lecture",
    pause: "Pause",
    observed: "Observé",
    predicted: "Prévision",
    map_unavailable: "Carte interactive indisponible",
  },
};

const LEVEL_LABEL_FR = { light: "Faible", moderate: "Modérée", heavy: "Forte" };

// Intensity thresholds on MeteoGroup's 0-100 scale.
const LEVELS = [
  { key: "light", min: 0.01, color: "#7cc4fa" },
  { key: "moderate", min: 20, color: "#3b82f6" },
  { key: "heavy", min: 50, color: "#7c3aed" },
];

const WEATHER_ICONS = {
  "clear-night": "mdi:weather-night",
  cloudy: "mdi:weather-cloudy",
  exceptional: "mdi:alert-circle-outline",
  fog: "mdi:weather-fog",
  hail: "mdi:weather-hail",
  lightning: "mdi:weather-lightning",
  "lightning-rainy": "mdi:weather-lightning-rainy",
  partlycloudy: "mdi:weather-partly-cloudy",
  pouring: "mdi:weather-pouring",
  rainy: "mdi:weather-rainy",
  snowy: "mdi:weather-snowy",
  "snowy-rainy": "mdi:weather-snowy-rainy",
  sunny: "mdi:weather-sunny",
  windy: "mdi:weather-windy",
  "windy-variant": "mdi:weather-windy-variant",
};

const levelOf = (v) => {
  let level = null;
  for (const l of LEVELS) if (v >= l.min) level = l;
  return level;
};

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function lang(hass) {
  const l = (hass?.locale?.language || hass?.language || "en").split("-")[0];
  return I18N[l] ? l : "en";
}

function t(hass, key, vars = {}) {
  const dict = I18N[lang(hass)];
  let s = dict[key] ?? I18N.en[key] ?? key;
  for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
  return s;
}

function levelLabel(hass, key, capitalize = false) {
  if (lang(hass) === "fr" && capitalize) return LEVEL_LABEL_FR[key] ?? key;
  const s = t(hass, key);
  return capitalize ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

function fmtTime(hass, date) {
  return date.toLocaleTimeString(hass?.locale?.language || undefined, { hour: "2-digit", minute: "2-digit" });
}

/** Turn the sensor attributes into a timeline relative to now. */
function buildNowcast(stateObj, now = new Date()) {
  const raw = stateObj?.attributes?.forecast;
  if (!Array.isArray(raw) || raw.length === 0) return null;
  const points = raw
    .map((p) => ({ time: new Date(p.datetime), avg: Number(p.avg) || 0, min: Number(p.min) || 0, max: Number(p.max) || 0 }))
    .filter((p) => !Number.isNaN(p.time.getTime()))
    .filter((p) => p.time.getTime() + 60_000 > now.getTime());
  if (points.length === 0) return null;

  const current = points[0];
  const raining = current.avg > 0;
  let start = null;
  let end = null;
  let peak = points[0];
  for (const p of points) {
    if (p.avg > peak.avg) peak = p;
    if (start === null && p.avg > 0) start = p;
    else if (start !== null && end === null && p.avg === 0) end = p;
  }
  const minutesUntil = start ? Math.max(0, Math.round((start.time - now) / 60_000)) : null;
  return {
    points,
    current,
    raining,
    start,
    end,
    peak: peak.avg > 0 ? peak : null,
    minutesUntil,
    last: points[points.length - 1],
    radarTime: stateObj.attributes.radar_time ? new Date(stateObj.attributes.radar_time) : null,
  };
}

// ---------------------------------------------------------------------------
// Card
// ---------------------------------------------------------------------------

class RainTodayCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hover = null;
    this._radarOpen = false;
    this._forecast = null;
    this._unsub = null;
    this._renderKey = "";
  }

  static getConfigElement() {
    return document.createElement("raintoday-card-editor");
  }

  static getStubConfig(hass) {
    const entity =
      Object.keys(hass.states).find((id) => id.startsWith("sensor.") && Array.isArray(hass.states[id].attributes?.forecast) && hass.entities?.[id]?.platform === "raintoday") ||
      Object.keys(hass.states).find((id) => id.startsWith("sensor.") && id.endsWith("precipitation_intensity")) ||
      "";
    return { entity };
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("RainToday card: `entity` is required (precipitation intensity sensor).");
    this._config = { show_radar: true, radar_open: false, forecast_days: 5, ...config };
    this._radarOpen = !!this._config.radar_open;
    this._renderKey = "";
    this._resubscribe();
    this._render();
  }

  set hass(hass) {
    const prev = this._hass;
    this._hass = hass;
    if (!prev || prev.connection !== hass.connection) this._resubscribe();
    const ids = [this._config?.entity, this._cameraId(), this._weatherId()];
    const key = ids.map((id) => (id ? hass.states[id]?.last_updated + hass.states[id]?.state : "")).join("|") + lang(hass);
    if (key !== this._renderKey) {
      this._renderKey = key;
      this._render();
    }
  }

  getCardSize() {
    return 4 + (this._radarOpen ? 7 : 0) + (this._weatherId() ? 2 : 0);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  connectedCallback() {
    this._timer = setInterval(() => this._render(), 30_000);
    this._resubscribe();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._viewer?.pause();
    this._unsubscribe();
  }

  // --- related entities ----------------------------------------------------

  _sibling(domain) {
    const hass = this._hass;
    const main = hass?.entities?.[this._config?.entity];
    if (!main?.device_id) return undefined;
    return Object.values(hass.entities).find((e) => e.device_id === main.device_id && e.entity_id.startsWith(`${domain}.`))?.entity_id;
  }

  _cameraId() {
    if (!this._config || this._config.show_radar === false) return undefined;
    return this._config.camera || this._sibling("camera");
  }

  _weatherId() {
    if (!this._config || !this._config.forecast_days) return undefined;
    return this._config.weather || this._sibling("weather");
  }

  _unsubscribe() {
    if (this._unsub) {
      this._unsub.then((fn) => fn && fn()).catch(() => {});
      this._unsub = null;
    }
  }

  _resubscribe() {
    this._unsubscribe();
    const weather = this._weatherId();
    if (!this._hass?.connection || !weather || !this.isConnected) return;
    this._forecastFor = weather;
    this._unsub = this._hass.connection
      .subscribeMessage(
        (msg) => {
          this._forecast = msg.forecast;
          this._render();
        },
        { type: "weather/subscribe_forecast", forecast_type: "daily", entity_id: weather },
      )
      .catch(() => null);
  }

  // --- rendering -----------------------------------------------------------

  _render() {
    if (!this._config || !this._hass) return;
    const hass = this._hass;
    const stateObj = hass.states[this._config.entity];
    const nowcast = buildNowcast(stateObj);
    const name = this._config.name ?? stateObj?.attributes?.friendly_name?.replace(/\s*(Precipitation intensity|Intensité des précipitations)\s*$/i, "") ?? "";

    this.shadowRoot.innerHTML = `
      <style>${STYLES}</style>
      <ha-card>
        <div class="card ${nowcast?.raining ? "is-raining" : ""} ${nowcast && !nowcast.raining && nowcast.start ? "is-coming" : ""}">
          ${this._renderHeader(nowcast, name)}
          ${nowcast ? this._renderChart(nowcast) : ""}
          ${this._renderRadar()}
          ${this._renderWeather()}
        </div>
      </ha-card>`;
    this._bind(nowcast);
  }

  _headline(nowcast) {
    const hass = this._hass;
    if (!nowcast) return { title: t(hass, "unavailable"), sub: t(hass, "check_entity", { entity: this._config.entity }) };
    const peak = nowcast.peak ? levelOf(nowcast.peak.avg) : null;
    const peakText = peak ? t(hass, "peak", { level: levelLabel(hass, peak.key), time: fmtTime(hass, nowcast.peak.time) }) : "";
    if (nowcast.raining) {
      const level = levelOf(nowcast.current.avg);
      return {
        title: `${t(hass, "rain_now")} · ${levelLabel(hass, level.key)}`,
        sub: nowcast.end ? t(hass, "until", { time: fmtTime(hass, nowcast.end.time) }) : t(hass, "for_hour"),
      };
    }
    if (nowcast.start) {
      return {
        title: nowcast.minutesUntil <= 1 ? t(hass, "rain_soon") : t(hass, "rain_in", { min: nowcast.minutesUntil }),
        sub: peakText.charAt(0).toUpperCase() + peakText.slice(1),
      };
    }
    return { title: t(hass, "no_rain"), sub: t(hass, "dry_until", { time: fmtTime(hass, nowcast.last.time) }) };
  }

  _renderHeader(nowcast, name) {
    const { title, sub } = this._headline(nowcast);
    const state = !nowcast ? "off" : nowcast.raining ? "rain" : nowcast.start ? "coming" : "dry";
    const radar = nowcast?.radarTime ? t(this._hass, "updated", { time: fmtTime(this._hass, nowcast.radarTime) }) : "";
    return `
      <div class="header">
        <div class="hero hero-${state}">${heroIcon(state)}</div>
        <div class="titles">
          <div class="eyebrow">${esc(name)}${name && radar ? '<span class="dot"></span>' : ""}${esc(radar)}</div>
          <div class="headline" id="headline">${esc(title)}</div>
          <div class="sub" id="sub">${esc(sub)}</div>
        </div>
      </div>`;
  }

  _renderChart(nowcast) {
    const hass = this._hass;
    const pts = nowcast.points;
    const n = pts.length;
    const scale = Math.max(60, ...pts.map((p) => p.max));
    const H = 100;
    const bars = pts
      .map((p, i) => {
        const level = levelOf(p.avg);
        const h = p.avg > 0 ? Math.max(4, (p.avg / scale) * H) : 0;
        const hiH = p.max > 0 ? Math.max(4, (p.max / scale) * H) : 0;
        return `<div class="bar" data-i="${i}">
            ${hiH ? `<span class="range" style="height:${hiH}%"></span>` : ""}
            ${h ? `<span class="fill" style="height:${h}%;--c:${level.color}"></span>` : `<span class="zero"></span>`}
          </div>`;
      })
      .join("");

    const ticks = [0, 15, 30, 45, 60]
      .filter((m) => m < n)
      .map((m) => {
        const left = (m / Math.max(1, n - 1)) * 100;
        const label = m === 0 ? t(hass, "now") : fmtTime(hass, pts[m].time);
        return `<span style="left:${left}%" class="${m === 0 ? "first" : ""} ${m === 60 || m === n - 1 ? "last" : ""}">${esc(label)}</span>`;
      })
      .join("");

    const guides = LEVELS.slice(1)
      .map((l) => `<div class="guide" style="bottom:${(l.min / scale) * 100}%"><span>${esc(levelLabel(hass, l.key, true))}</span></div>`)
      .join("");

    return `
      <div class="chart-wrap">
        <div class="chart" id="chart" role="img" aria-label="${esc(this._headline(nowcast).title)}">
          ${guides}
          <div class="bars" style="--n:${n}">${bars}</div>
          <div class="cursor" id="cursor"><span id="cursor-label"></span></div>
        </div>
        <div class="axis">${ticks}</div>
      </div>`;
  }

  _renderRadar() {
    const id = this._cameraId();
    const cam = id && this._hass.states[id];
    if (!cam) return "";
    const src = cam.attributes.entity_picture
      ? `${cam.attributes.entity_picture}${cam.attributes.entity_picture.includes("?") ? "&" : "?"}t=${encodeURIComponent(cam.last_updated)}`
      : "";
    const time = cam.attributes.radar_time ? fmtTime(this._hass, new Date(cam.attributes.radar_time)) : "";
    return `
      <div class="section">
        <button class="toggle" id="radar-toggle" aria-expanded="${this._radarOpen}">
          <ha-icon icon="mdi:radar"></ha-icon>
          <span class="tlabel">${esc(this._radarOpen ? t(this._hass, "hide_radar") : t(this._hass, "radar"))}</span>
          ${time ? `<span class="pill">${esc(time)}</span>` : ""}
          <span class="chev ${this._radarOpen ? "open" : ""}"></span>
        </button>
        ${
          this._radarOpen && cam.attributes.frames_api
            ? `<div class="radar-slot" id="radar-slot"></div>`
            : this._radarOpen && src
            ? `<div class="radar ${cam.attributes.map ? "is-map" : ""}"><canvas id="radar-canvas" data-src="${esc(src)}" data-map="${cam.attributes.map ? "1" : ""}" role="img" aria-label="${esc(t(this._hass, "radar"))}"></canvas>
                <div class="radar-legend">${LEVELS.map((l) => `<span><i style="background:${l.color}"></i>${esc(levelLabel(this._hass, l.key, true))}</span>`).join("")}</div></div>`
            : ""
        }
      </div>`;
  }

  _renderWeather() {
    const id = this._weatherId();
    const w = id && this._hass.states[id];
    if (!w) return "";
    const hass = this._hass;
    const unit = w.attributes.temperature_unit || "°";
    const days = (this._forecast || []).slice(0, this._config.forecast_days);
    const today = new Date().toDateString();
    const dayName = (d) =>
      d.toDateString() === today ? t(hass, "today") : d.toLocaleDateString(hass.locale?.language || undefined, { weekday: "short" });
    const round = (v) => (v === undefined || v === null ? "–" : Math.round(v));
    return `
      <div class="weather">
        <div class="now-weather">
          <ha-icon icon="${WEATHER_ICONS[w.state] || "mdi:weather-cloudy"}"></ha-icon>
          <div>
            <div class="temp">${round(w.attributes.temperature)}<small>${esc(unit)}</small></div>
            <div class="cond">${esc(hass.formatEntityState ? hass.formatEntityState(w) : w.state)}</div>
          </div>
        </div>
        <div class="days">
          ${days
            .map(
              (d) => `<div class="day">
                <span class="dname">${esc(dayName(new Date(d.datetime)))}</span>
                <ha-icon icon="${WEATHER_ICONS[d.condition] || "mdi:weather-cloudy"}"></ha-icon>
                <span class="hi">${round(d.temperature)}°</span>
                <span class="lo">${round(d.templow)}°</span>
                ${d.precipitation_probability ? `<span class="pp">${Math.round(d.precipitation_probability)}%</span>` : ""}
              </div>`,
            )
            .join("")}
        </div>
      </div>`;
  }

  _paintRadar() {
    const canvas = this.shadowRoot.getElementById("radar-canvas");
    if (!canvas) return;
    const src = canvas.dataset.src;
    const draw = (img) => {
      canvas.width = img.naturalWidth || img.width;
      canvas.height = img.naturalHeight || img.height;
      canvas.getContext("2d").drawImage(img, 0, 0);
    };
    const cached = this._radarCache;
    if (cached && cached.src === src) return draw(cached.image);
    if (canvas.dataset.map) {
      const plain = new Image();
      plain.onload = () => {
        this._radarCache = { src, image: plain };
        draw(plain);
      };
      plain.src = src;
      return;
    }
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      // Recolor the grayscale radar: black -> transparent, echoes -> intensity palette.
      const work = document.createElement("canvas");
      work.width = img.naturalWidth;
      work.height = img.naturalHeight;
      const ctx = work.getContext("2d");
      ctx.drawImage(img, 0, 0);
      try {
        const data = ctx.getImageData(0, 0, work.width, work.height);
        const px = data.data;
        for (let i = 0; i < px.length; i += 4) {
          const v = (px[i] + px[i + 1] + px[i + 2]) / 3;
          if (v < 28) {
            px[i + 3] = 0;
            continue;
          }
          const [r, g, b] = radarColor(v);
          px[i] = r;
          px[i + 1] = g;
          px[i + 2] = b;
          px[i + 3] = Math.min(255, 120 + v);
        }
        ctx.putImageData(data, 0, 0);
      } catch (_err) {
        // Cross-origin image without CORS: keep the original rendering.
      }
      this._radarCache = { src, image: work };
      draw(work);
    };
    img.onerror = () => {
      if (!img.crossOrigin) return;
      img.removeAttribute("crossorigin");
      img.crossOrigin = null;
      img.src = src;
    };
    img.src = src;
  }

  _bind(nowcast) {
    const root = this.shadowRoot;
    this._paintRadar();
    const slot = root.getElementById("radar-slot");
    const camId = this._cameraId();
    if (slot && camId) {
      this._viewer ||= new RadarViewer(this);
      this._viewer.mount(slot, this._hass.states[camId]);
    } else {
      this._viewer?.pause();
    }
    root.getElementById("radar-toggle")?.addEventListener("click", () => {
      this._radarOpen = !this._radarOpen;
      this._render();
    });

    const chart = root.getElementById("chart");
    if (!chart || !nowcast) return;
    const headline = root.getElementById("headline");
    const sub = root.getElementById("sub");
    const cursor = root.getElementById("cursor");
    const label = root.getElementById("cursor-label");
    const base = this._headline(nowcast);
    const hass = this._hass;

    const show = (ev) => {
      const rect = chart.getBoundingClientRect();
      const x = Math.min(Math.max(ev.clientX - rect.left, 0), rect.width);
      const i = Math.min(nowcast.points.length - 1, Math.floor((x / rect.width) * nowcast.points.length));
      const p = nowcast.points[i];
      const level = levelOf(p.avg);
      cursor.style.left = `${((i + 0.5) / nowcast.points.length) * 100}%`;
      cursor.classList.add("on");
      label.textContent = fmtTime(hass, p.time);
      headline.textContent = level ? `${levelLabel(hass, level.key, true)} · ${Math.round(p.avg)}` : t(hass, "none");
      const mins = Math.max(0, Math.round((p.time - new Date()) / 60_000));
      sub.textContent = mins === 0 ? t(hass, "now") : `${fmtTime(hass, p.time)} · +${mins} ${t(hass, "minutes")}`;
      root.querySelectorAll(".bar.active").forEach((b) => b.classList.remove("active"));
      root.querySelector(`.bar[data-i="${i}"]`)?.classList.add("active");
      this._viewer?.preview(p.time);
    };
    const hide = () => {
      cursor.classList.remove("on");
      headline.textContent = base.title;
      sub.textContent = base.sub;
      root.querySelectorAll(".bar.active").forEach((b) => b.classList.remove("active"));
      this._viewer?.endPreview();
    };
    chart.addEventListener("pointermove", show);
    chart.addEventListener("pointerdown", show);
    chart.addEventListener("pointerleave", hide);
    chart.addEventListener("pointerup", (ev) => ev.pointerType !== "mouse" && setTimeout(hide, 1200));
  }
}


// ---------------------------------------------------------------------------
// Interactive radar map with timeline (Leaflet, bundled with the integration)
// ---------------------------------------------------------------------------

const STATIC_BASE = new URL(".", import.meta.url).pathname.replace(/\/$/, "");
const PLAY_ICON = '<svg viewBox="0 0 24 24"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>';
const PAUSE_ICON = '<svg viewBox="0 0 24 24"><rect x="6.5" y="5" width="4" height="14" rx="1.2"/><rect x="13.5" y="5" width="4" height="14" rx="1.2"/></svg>';

class RadarViewer {
  constructor(card) {
    this.card = card;
    this.frames = [];
    this.layers = new Map();
    this.index = -1;
    this.playing = false;
    this.version = null;
    this.ready = null;
    this.host = document.createElement("div");
    this.host.className = "rviewer";
    this.host.innerHTML = `
      <link rel="stylesheet" href="${STATIC_BASE}/vendor/leaflet.css">
      <div class="rv-stage">
        <div class="rv-map"></div>
        <div class="rv-badge"></div>
        <div class="rv-legend"></div>
      </div>
      <div class="rv-timeline">
        <button class="rv-play" type="button"></button>
        <div class="rv-track">
          <div class="rv-zone"></div>
          <input class="rv-range" type="range" min="0" max="0" step="any" value="0">
          <div class="rv-ticks"></div>
        </div>
      </div>`;
    this.mapEl = this.host.querySelector(".rv-map");
    this.badge = this.host.querySelector(".rv-badge");
    this.range = this.host.querySelector(".rv-range");
    this.playBtn = this.host.querySelector(".rv-play");
    this.range.addEventListener("input", () => {
      this.pause();
      this.setPosition(Number(this.range.value));
    });
    this.range.addEventListener("pointerdown", () => (this.dragging = true));
    // Snap to the nearest real radar image when the slider is released.
    this.range.addEventListener("change", () => {
      this.dragging = false;
      this.setPosition(Math.round(Number(this.range.value)));
    });
    this.playBtn.addEventListener("click", () => (this.playing ? this.pause() : this.play()));
  }

  get hass() {
    return this.card._hass;
  }

  mount(slot, cam) {
    slot.appendChild(this.host);
    const hass = this.hass;
    this.host.classList.toggle("dark", !!hass.themes?.darkMode);
    this.host.querySelector(".rv-legend").innerHTML = LEVELS.map(
      (l) => `<span><i style="background:${l.color}"></i>${esc(levelLabel(hass, l.key, true))}</span>`,
    ).join("");
    this._renderPlay();
    if (!this.ready) {
      this.ready = this._init(cam).catch((err) => this._fail(err));
    } else {
      requestAnimationFrame(() => this.map?.invalidateSize());
      if (cam?.attributes.radar_time !== this.version) this.ready = this.ready.then(() => this._refresh(cam)).catch(() => {});
    }
  }

  async _init(cam) {
    const L = await import(`${STATIC_BASE}/vendor/leaflet-src.esm.js`);
    this.L = L;
    this.map = L.map(this.mapEl, { zoomControl: true, scrollWheelZoom: false, minZoom: 4, maxZoom: 12, zoomSnap: 0.5 });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      className: "rv-tiles",
      // Home Assistant sends "Referrer-Policy: no-referrer"; OpenStreetMap blocks tile requests without a Referer.
      referrerPolicy: "strict-origin-when-cross-origin",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
    }).addTo(this.map);
    // Wheel zoom only once the map has been clicked, so the dashboard still scrolls.
    this.map.on("focus click", () => this.map.scrollWheelZoom.enable());
    this.map.on("blur", () => this.map.scrollWheelZoom.disable());
    await this._refresh(cam, true);
  }

  async _refresh(cam, first = false) {
    if (!cam?.attributes.frames_api) return;
    this.version = cam.attributes.radar_time;
    const L = this.L;
    const data = await this.hass.callApi("GET", cam.attributes.frames_api);
    if (first) {
      this.map.setView(data.center, data.zoom);
      L.circleMarker(data.center, { radius: 6, color: "#fff", weight: 3, fillColor: "#2563eb", fillOpacity: 1, interactive: false }).addTo(this.map);
    }
    const wanted = new Set(data.frames.map((f) => f.path));
    for (const [path, layer] of this.layers) {
      if (!wanted.has(path)) {
        layer.remove();
        this.layers.delete(path);
      }
    }
    const missing = data.frames.filter((f) => !this.layers.has(f.path));
    const signed = await Promise.all(
      missing.map((f) => this.hass.callWS({ type: "auth/sign_path", path: f.path, expires: 7200 })),
    );
    missing.forEach((f, i) => {
      const layer = L.imageOverlay(signed[i].path, data.bounds, { opacity: 0, interactive: false, className: "rv-radar" });
      layer.addTo(this.map);
      this.layers.set(f.path, layer);
    });
    this.frames = data.frames.map((f) => ({ ...f, time: new Date(f.time) }));
    this.lastObserved = Math.max(0, this.frames.map((f) => f.forecast).lastIndexOf(false));
    this._renderTimeline();
    this.visible = new Set();
    for (const layer of this.layers.values()) layer.setOpacity(0);
    if (!this.playing && !this.previewing) this.setPosition(this.lastObserved);
    else this.setPosition(Math.min(this.position ?? this.lastObserved, this.frames.length - 1));
  }

  _renderTimeline() {
    const n = this.frames.length;
    const hass = this.hass;
    this.range.max = String(Math.max(0, n - 1));
    const pct = (i) => (n > 1 ? (i / (n - 1)) * 100 : 0);
    const zone = this.host.querySelector(".rv-zone");
    zone.style.left = `${pct(this.lastObserved)}%`;
    zone.style.right = "0";
    const marks = [0, this.lastObserved, n - 1].filter((v, i, a) => a.indexOf(v) === i);
    this.host.querySelector(".rv-ticks").innerHTML = marks
      .map((i) => {
        const label = i === this.lastObserved ? t(hass, "now") : fmtTime(hass, this.frames[i].time);
        const cls = i === 0 ? "first" : i === n - 1 ? "last" : "mid";
        return `<span class="${cls}" style="left:${pct(i)}%">${esc(label)}</span>`;
      })
      .join("");
  }

  show(i) {
    this.setPosition(i);
  }

  /**
   * Continuous position on the timeline (e.g. 3.4 = 40% between frames 3 and 4).
   * Two consecutive frames are cross-faded; both stay fully visible around the midpoint
   * so the rain never dims while blending.
   */
  setPosition(pos) {
    const n = this.frames.length;
    if (!n) return;
    pos = Math.max(0, Math.min(pos, n - 1));
    const i0 = Math.floor(pos);
    const i1 = Math.min(i0 + 1, n - 1);
    const f = pos - i0;
    const next = new Map([[this.frames[i0].path, i1 === i0 ? 1 : Math.min(1, 2 * (1 - f))]]);
    if (i1 !== i0) next.set(this.frames[i1].path, Math.min(1, 2 * f));
    for (const path of this.visible ?? []) if (!next.has(path)) this.layers.get(path)?.setOpacity(0);
    for (const [path, opacity] of next) this.layers.get(path)?.setOpacity(opacity);
    this.visible = new Set(next.keys());

    this.position = pos;
    this.index = Math.round(pos);
    if (!this.dragging) this.range.value = String(pos);
    const a = this.frames[i0];
    const b = this.frames[i1];
    const time = new Date(a.time.getTime() + (b.time - a.time) * f);
    const forecast = (f < 0.5 ? a : b).forecast;
    const hass = this.hass;
    const label = `${fmtTime(hass, time)} · ${t(hass, forecast ? "predicted" : "observed")}`;
    if (label !== this._badgeLabel) {
      this._badgeLabel = label;
      this.badge.textContent = label;
      this.badge.classList.toggle("is-forecast", forecast);
    }
  }

  play() {
    const n = this.frames.length;
    if (!n) return;
    this.playing = true;
    this._renderPlay();
    if ((this.position ?? 0) >= n - 1) this.setPosition(0);
    const FRAMES_PER_SECOND = 3;
    const HOLD_MS = 1200;
    let last = performance.now();
    let hold = 0;
    cancelAnimationFrame(this.raf);
    const step = (now) => {
      if (!this.playing) return;
      const dt = Math.min(100, now - last);
      last = now;
      const end = this.frames.length - 1;
      if (this.position >= end) {
        hold += dt;
        if (hold >= HOLD_MS) {
          hold = 0;
          this.setPosition(0);
        }
      } else {
        this.setPosition(Math.min(end, this.position + (dt / 1000) * FRAMES_PER_SECOND));
      }
      this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }

  pause() {
    this.playing = false;
    cancelAnimationFrame(this.raf);
    this._renderPlay();
  }

  _positionAt(time) {
    const frames = this.frames;
    if (time <= frames[0].time) return 0;
    for (let i = 0; i < frames.length - 1; i++) {
      if (time <= frames[i + 1].time) return i + (time - frames[i].time) / (frames[i + 1].time - frames[i].time);
    }
    return frames.length - 1;
  }

  preview(time) {
    if (!this.frames.length || this.playing) return;
    if (!this.previewing) this.before = this.position;
    this.previewing = true;
    this.setPosition(this._positionAt(time));
  }

  endPreview() {
    if (!this.previewing) return;
    this.previewing = false;
    if (!this.playing) this.setPosition(this.before ?? this.lastObserved);
  }

  _renderPlay() {
    const hass = this.hass;
    this.playBtn.innerHTML = this.playing ? PAUSE_ICON : PLAY_ICON;
    this.playBtn.setAttribute("aria-label", t(hass, this.playing ? "pause" : "play"));
    this.playBtn.title = t(hass, this.playing ? "pause" : "play");
  }

  _fail(err) {
    console.warn("RainToday: interactive radar map unavailable", err);
    this.host.querySelector(".rv-stage").innerHTML = `<div class="rv-error">${esc(t(this.hass, "map_unavailable"))}</div>`;
    this.host.querySelector(".rv-timeline").remove();
  }
}

const RADAR_STOPS = [
  [28, [125, 196, 250]],
  [90, [59, 130, 246]],
  [150, [124, 58, 237]],
  [210, [219, 39, 119]],
  [255, [250, 204, 21]],
];

function radarColor(v) {
  for (let i = 1; i < RADAR_STOPS.length; i++) {
    const [v1, c1] = RADAR_STOPS[i];
    const [v0, c0] = RADAR_STOPS[i - 1];
    if (v <= v1) {
      const f = (v - v0) / (v1 - v0);
      return [0, 1, 2].map((k) => Math.round(c0[k] + (c1[k] - c0[k]) * f));
    }
  }
  return RADAR_STOPS[RADAR_STOPS.length - 1][1];
}

function heroIcon(state) {
  const cloud = `<path class="cloud" d="M17.5 30h17a7.5 7.5 0 0 0 .9-14.95A10 10 0 0 0 16.2 17.6 6.25 6.25 0 0 0 17.5 30z"/>`;
  if (state === "dry") {
    return `<svg viewBox="0 0 48 48" aria-hidden="true">
      <g class="sun"><circle cx="24" cy="24" r="8"/>${[0, 45, 90, 135, 180, 225, 270, 315]
        .map((a) => `<line x1="24" y1="9" x2="24" y2="13" transform="rotate(${a} 24 24)"/>`)
        .join("")}</g></svg>`;
  }
  if (state === "off") {
    return `<svg viewBox="0 0 48 48" aria-hidden="true"><g transform="translate(0 2)">${cloud}</g></svg>`;
  }
  const drops = [14, 22, 30]
    .map((x, i) => `<line class="drop" style="animation-delay:${i * 0.25}s" x1="${x + 4}" y1="34" x2="${x + 1}" y2="41"/>`)
    .join("");
  return `<svg viewBox="0 0 48 48" aria-hidden="true">${cloud}${drops}</svg>`;
}

const STYLES = `
  :host {
    --rt-accent: #3b82f6;
    --rt-text: var(--primary-text-color, #111827);
    --rt-muted: var(--secondary-text-color, #6b7280);
    --rt-surface: color-mix(in srgb, var(--rt-text) 5%, transparent);
    --rt-line: color-mix(in srgb, var(--rt-text) 10%, transparent);
    display: block;
  }
  ha-card { overflow: hidden; height: 100%; }
  .card {
    padding: 18px 18px 16px;
    display: flex; flex-direction: column; gap: 16px;
    background:
      radial-gradient(120% 80% at 0% 0%, color-mix(in srgb, #fbbf24 10%, transparent), transparent 60%);
    transition: background .6s ease;
  }
  .card.is-raining, .card.is-coming {
    background:
      radial-gradient(120% 80% at 0% 0%, color-mix(in srgb, var(--rt-accent) 16%, transparent), transparent 60%);
  }

  /* header */
  .header { display: flex; align-items: center; gap: 14px; }
  .hero {
    flex: none; width: 52px; height: 52px; border-radius: 16px;
    display: grid; place-items: center;
    background: var(--rt-surface);
  }
  .hero svg { width: 40px; height: 40px; overflow: visible; }
  .hero .cloud { fill: color-mix(in srgb, var(--rt-text) 22%, transparent); }
  .hero-rain .cloud, .hero-coming .cloud { fill: color-mix(in srgb, var(--rt-accent) 55%, var(--rt-text) 10%); }
  .hero .drop {
    stroke: var(--rt-accent); stroke-width: 2.6; stroke-linecap: round;
    animation: fall 1s cubic-bezier(.5,0,1,1) infinite;
  }
  .hero-coming .drop { animation-duration: 1.8s; opacity: .7; }
  .hero .sun circle { fill: #fbbf24; }
  .hero .sun line { stroke: #fbbf24; stroke-width: 2.6; stroke-linecap: round; }
  .hero .sun { transform-origin: 24px 24px; animation: spin 24s linear infinite; }
  @keyframes fall { 0% { transform: translateY(-6px); opacity: 0 } 30% { opacity: 1 } 100% { transform: translateY(5px); opacity: 0 } }
  @keyframes spin { to { transform: rotate(360deg) } }

  .titles { min-width: 0; }
  .eyebrow {
    font-size: 12px; font-weight: 500; letter-spacing: .02em; color: var(--rt-muted);
    display: flex; align-items: center; gap: 6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .dot { width: 3px; height: 3px; border-radius: 50%; background: currentColor; opacity: .6; }
  .headline {
    font-size: 22px; line-height: 1.2; font-weight: 650; letter-spacing: -.015em; color: var(--rt-text);
    margin-top: 2px; font-variant-numeric: tabular-nums;
  }
  .sub { font-size: 14px; color: var(--rt-muted); margin-top: 2px; font-variant-numeric: tabular-nums; min-height: 1.2em; }

  /* chart */
  .chart-wrap { display: flex; flex-direction: column; gap: 6px; margin-top: 10px; }
  .chart {
    position: relative; height: 112px; touch-action: pan-y; cursor: crosshair;
    border-bottom: 1px solid var(--rt-line);
  }
  .bars {
    position: absolute; inset: 0; display: grid; align-items: end;
    grid-template-columns: repeat(var(--n), 1fr); gap: 2px;
  }
  .bar { position: relative; height: 100%; display: flex; align-items: flex-end; justify-content: center; }
  .fill, .range { position: absolute; bottom: 0; left: 0; right: 0; border-radius: 3px 3px 1px 1px; }
  .fill {
    background: linear-gradient(to top, color-mix(in srgb, var(--c) 75%, transparent), var(--c));
    transition: height .5s cubic-bezier(.2,.8,.2,1), filter .15s;
  }
  .range { background: color-mix(in srgb, var(--rt-accent) 14%, transparent); }
  .zero { width: 3px; height: 3px; border-radius: 50%; background: var(--rt-line); margin-bottom: 2px; }
  .bar.active .fill { filter: brightness(1.15) saturate(1.2); }
  .bar.active .zero { background: var(--rt-muted); }
  .guide {
    position: absolute; left: 0; right: 0; border-top: 1px dashed var(--rt-line); pointer-events: none;
  }
  .guide span {
    position: absolute; right: 0; bottom: 2px; font-size: 10px; font-weight: 500;
    color: var(--rt-muted); opacity: .8; text-transform: uppercase; letter-spacing: .04em;
  }
  .cursor {
    position: absolute; top: -4px; bottom: 0; width: 0; border-left: 1.5px solid var(--rt-text);
    opacity: 0; transition: opacity .15s; pointer-events: none;
  }
  .cursor.on { opacity: .55; }
  .cursor span {
    position: absolute; top: -18px; transform: translateX(-50%); font-size: 11px; font-weight: 600;
    background: var(--rt-text); color: var(--card-background-color, #fff); padding: 1px 6px; border-radius: 6px;
    white-space: nowrap;
  }
  .axis { position: relative; height: 16px; font-size: 11px; color: var(--rt-muted); font-variant-numeric: tabular-nums; }
  .axis span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
  .axis span.first { transform: none; font-weight: 600; color: var(--rt-text); }
  .axis span.last { transform: translateX(-100%); }

  /* radar */
  .section { display: flex; flex-direction: column; gap: 10px; }
  .toggle {
    all: unset; cursor: pointer; display: flex; align-items: center; gap: 8px;
    padding: 9px 12px; border-radius: 12px; background: var(--rt-surface);
    font-size: 14px; font-weight: 500; color: var(--rt-text);
    transition: background .2s;
  }
  .toggle:hover { background: color-mix(in srgb, var(--rt-text) 9%, transparent); }
  .toggle:focus-visible { outline: 2px solid var(--rt-accent); outline-offset: 2px; }
  .toggle ha-icon { --mdc-icon-size: 18px; color: var(--rt-accent); }
  .tlabel { flex: 1; }
  .pill {
    font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
    background: color-mix(in srgb, var(--rt-accent) 15%, transparent); color: var(--rt-accent);
  }
  .chev {
    width: 7px; height: 7px; border-right: 2px solid var(--rt-muted); border-bottom: 2px solid var(--rt-muted);
    transform: rotate(45deg) translateY(-2px); transition: transform .25s; margin: 0 4px;
  }
  .chev.open { transform: rotate(-135deg) translateY(-2px); }
  .radar {
    position: relative; border-radius: 14px; overflow: hidden; animation: reveal .35s ease;
    background:
      radial-gradient(circle, color-mix(in srgb, var(--rt-text) 9%, transparent) 1px, transparent 1.2px) 0 0 / 14px 14px,
      var(--rt-surface);
  }
  .radar canvas { display: block; width: 100%; height: auto; }
  .radar.is-map .radar-legend { bottom: auto; top: 10px; }
  .radar-legend {
    position: absolute; left: 10px; bottom: 10px; display: flex; gap: 10px; padding: 5px 10px; border-radius: 999px;
    font-size: 11px; font-weight: 500; color: var(--rt-text);
    background: color-mix(in srgb, var(--card-background-color, #fff) 80%, transparent); backdrop-filter: blur(8px);
  }
  .radar-legend span { display: inline-flex; align-items: center; gap: 5px; }
  .radar-legend i { width: 8px; height: 8px; border-radius: 50%; }
  @keyframes reveal { from { opacity: 0; transform: translateY(-4px) } to { opacity: 1; transform: none } }


  /* interactive radar */
  .radar-slot { animation: reveal .35s ease; }
  .rviewer { display: flex; flex-direction: column; gap: 10px; }
  .rv-stage { position: relative; border-radius: 14px; overflow: hidden; background: var(--rt-surface); isolation: isolate; }
  .rv-map { height: 320px; background: var(--rt-surface); font-family: inherit; }
  .rv-tiles { filter: grayscale(.85) brightness(1.03) contrast(.92); }
  .rviewer.dark .rv-tiles { filter: grayscale(1) invert(1) brightness(.9) contrast(.85); }
  .rv-radar { opacity: 0; image-rendering: auto; will-change: opacity; }
  .rv-badge, .rv-legend {
    position: absolute; z-index: 500; pointer-events: none;
    background: color-mix(in srgb, var(--card-background-color, #fff) 82%, transparent); backdrop-filter: blur(8px);
    color: var(--rt-text); border-radius: 999px; font-size: 12px; font-weight: 600;
  }
  .rv-badge { top: 10px; right: 10px; padding: 4px 10px; font-variant-numeric: tabular-nums; }
  .rv-badge.is-forecast { color: var(--rt-accent); }
  .rv-legend { left: 10px; bottom: 10px; display: flex; gap: 10px; padding: 5px 10px; font-weight: 500; font-size: 11px; }
  .rv-legend span { display: inline-flex; align-items: center; gap: 5px; }
  .rv-legend i { width: 8px; height: 8px; border-radius: 50%; }
  .rv-error { height: 160px; display: grid; place-items: center; color: var(--rt-muted); font-size: 13px; }
  .rv-stage .leaflet-control-zoom { border: none; box-shadow: 0 1px 4px rgba(0,0,0,.18); border-radius: 10px; overflow: hidden; }
  .rv-stage .leaflet-control-zoom a {
    background: color-mix(in srgb, var(--card-background-color, #fff) 90%, transparent); color: var(--rt-text);
    border-bottom-color: var(--rt-line);
  }
  .rv-stage .leaflet-control-attribution {
    background: color-mix(in srgb, var(--card-background-color, #fff) 75%, transparent); color: var(--rt-muted);
    font-size: 10px; border-top-left-radius: 6px;
  }
  .rv-stage .leaflet-control-attribution a { color: inherit; }
  .rv-stage .leaflet-container { font: inherit; background: var(--rt-surface); }

  .rv-timeline { display: flex; align-items: center; gap: 12px; padding: 0 2px; }
  .rv-play {
    all: unset; cursor: pointer; flex: none; width: 36px; height: 36px; border-radius: 50%;
    display: grid; place-items: center; background: var(--rt-accent); color: #fff;
    box-shadow: 0 2px 8px color-mix(in srgb, var(--rt-accent) 40%, transparent); transition: transform .15s;
  }
  .rv-play:hover { transform: scale(1.06); }
  .rv-play:focus-visible { outline: 2px solid var(--rt-accent); outline-offset: 3px; }
  .rv-play svg { width: 18px; height: 18px; fill: currentColor; }
  .rv-track { position: relative; flex: 1; height: 36px; }
  .rv-zone {
    position: absolute; top: 10px; height: 6px; border-radius: 999px; pointer-events: none;
    background: repeating-linear-gradient(90deg, color-mix(in srgb, var(--rt-accent) 35%, transparent) 0 4px, transparent 4px 7px);
  }
  .rv-range {
    -webkit-appearance: none; appearance: none; position: absolute; left: 0; right: 0; top: 4px; width: 100%;
    height: 18px; margin: 0; background: transparent; cursor: pointer;
  }
  .rv-range::-webkit-slider-runnable-track { height: 6px; border-radius: 999px; background: var(--rt-line); }
  .rv-range::-moz-range-track { height: 6px; border-radius: 999px; background: var(--rt-line); }
  .rv-range::-webkit-slider-thumb {
    -webkit-appearance: none; width: 18px; height: 18px; margin-top: -6px; border-radius: 50%;
    background: var(--card-background-color, #fff); border: 3px solid var(--rt-accent); box-shadow: 0 1px 4px rgba(0,0,0,.2);
  }
  .rv-range::-moz-range-thumb {
    width: 12px; height: 12px; border-radius: 50%; background: var(--card-background-color, #fff);
    border: 3px solid var(--rt-accent); box-shadow: 0 1px 4px rgba(0,0,0,.2);
  }
  .rv-ticks { position: absolute; left: 9px; right: 9px; top: 22px; height: 14px; font-size: 11px; color: var(--rt-muted); font-variant-numeric: tabular-nums; }
  .rv-ticks span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
  .rv-ticks span.first { transform: none; }
  .rv-ticks span.last { transform: translateX(-100%); }
  .rv-ticks span.mid { font-weight: 600; color: var(--rt-text); }

  /* weather */
  .weather {
    display: flex; align-items: center; gap: 14px; padding-top: 14px; border-top: 1px solid var(--rt-line);
  }
  .now-weather { display: flex; align-items: center; gap: 8px; flex: none; }
  .now-weather ha-icon { --mdc-icon-size: 34px; color: var(--rt-text); }
  .temp { font-size: 24px; font-weight: 650; letter-spacing: -.02em; line-height: 1; color: var(--rt-text); }
  .temp small { font-size: 13px; font-weight: 500; color: var(--rt-muted); margin-left: 1px; }
  .cond { font-size: 12px; color: var(--rt-muted); margin-top: 3px; text-transform: capitalize; }
  .days {
    flex: 1; display: grid; grid-auto-flow: column; grid-auto-columns: minmax(42px, 1fr); gap: 4px;
    overflow-x: auto; scrollbar-width: none;
  }
  .days::-webkit-scrollbar { display: none; }
  .day {
    display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 2px; border-radius: 12px;
    font-variant-numeric: tabular-nums;
  }
  .day:first-child { background: var(--rt-surface); }
  .dname { font-size: 11px; font-weight: 600; color: var(--rt-muted); text-transform: capitalize; }
  .day ha-icon { --mdc-icon-size: 22px; color: var(--rt-text); margin: 2px 0; }
  .hi { font-size: 13px; font-weight: 600; color: var(--rt-text); }
  .lo { font-size: 12px; color: var(--rt-muted); }
  .pp { font-size: 10px; font-weight: 600; color: var(--rt-accent); }

  @media (prefers-reduced-motion: reduce) {
    .hero .drop, .hero .sun { animation: none; }
    .fill { transition: none; }
  }
`;

// ---------------------------------------------------------------------------
// Visual editor
// ---------------------------------------------------------------------------

class RainTodayCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._update();
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  _update() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => t(this._hass, s.name);
      this._form.addEventListener("value-changed", (ev) => {
        const config = { ...ev.detail.value };
        for (const k of Object.keys(config)) if (config[k] === "" || config[k] === undefined) delete config[k];
        this._config = config;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { show_radar: true, radar_open: false, forecast_days: 5, ...this._config };
    this._form.schema = [
      { name: "entity", required: true, selector: { entity: { domain: "sensor", integration: "raintoday" } } },
      { name: "name", selector: { text: {} } },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "show_radar", selector: { boolean: {} } },
          { name: "radar_open", selector: { boolean: {} } },
        ],
      },
      { name: "camera", selector: { entity: { domain: "camera" } } },
      { name: "weather", selector: { entity: { domain: "weather" } } },
      { name: "forecast_days", selector: { number: { min: 0, max: 7, mode: "slider" } } },
    ];
  }
}

if (!customElements.get("raintoday-card")) customElements.define("raintoday-card", RainTodayCard);
if (!customElements.get("raintoday-card-editor")) customElements.define("raintoday-card-editor", RainTodayCardEditor);

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "raintoday-card")) {
  window.customCards.push({
    type: "raintoday-card",
    name: "RainToday",
    description: "Minute-by-minute rain nowcast, radar and forecast.",
    preview: true,
    documentationURL: "https://github.com/cldt-fr/home-assistant-raintoday",
  });
}

console.info(`%c RAINTODAY-CARD %c ${CARD_VERSION} `, "color:#fff;background:#3b82f6;font-weight:700;border-radius:4px 0 0 4px", "color:#3b82f6;background:#e0edff;border-radius:0 4px 4px 0");
