/* Skitracks card: groomed cross-country tracks on a Kartverket map. No dependencies. */
(() => {
const TAG = "skitracks-card";
const TILES = "https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/{z}/{y}/{x}.png";
// Same age scale as Skiappen: [max hours, colour]
const AGES = [
  [3, "#45F010"], [12, "#009F10"], [24, "#FDD800"], [48, "#EDB000"],
  [168, "#3AA0FF"], [360, "#7570B3"], [Infinity, "#666666"],
];
const FAV_KEY = "skitracks-card-favorites-shown";
const LIVE_KEY = "skitracks-card-live-open";
const TEXT = {
  en: {
    sport: "Cross-country skiing",
    on: "ON", off: "OFF", liveTitle: "Being prepared now in Norway", liveNone: "No machines are working right now.",
    favorites: "Show or hide favourites", addFav: "Add to favourites", removeFav: "Remove from favourites",
    noFav: "Tap ☆ on a track to add it here.", favFailed: "Could not save favourite",
    title: "Ski tracks", find: "Find a cross-country track, club or place…", zoomIn: "Zoom in", zoomOut: "Zoom out",
    showMine: "Show all my tracks", myPosition: "My position", searchArea: "Search this area",
    loading: "Loading tracks…", retry: "Failed, try again", noHits: "No matches.", showArea: "show area",
    searchFailed: "Search failed", loadFailed: "Could not load tracks", noneRadius: "No tracks within the radius.",
    noneArea: "No tracks in this area.", inView: "Tracks in this map view", near: "Tracks near", away: "km away",
    lastDay: "km last 24 h", credit: "tracks", legend: ["< 3 h", "< 12 h", "< 24 h", "< 48 h", "< 7 d", "< 15 d", "older / unknown"],
    unknown: "unknown", now: "Being prepared now", recent: "Machine here within the last hour", machine: "Machine", min: "min ago", hours: "h ago", days: "d ago", kinds: {
      By: "City", Tettsted: "Town", Bygd: "Village", Tettbebyggelse: "Built-up area", Skisenter: "Ski centre",
      Alpinanlegg: "Alpine resort", Idrettsanlegg: "Sports ground", Utmarksnavn: "Outfield area",
      "Fjellområde": "Mountain area", Fjell: "Mountain", "Ås": "Hill", "Heiområde": "Moorland", Kommune: "Municipality",
    },
  },
  no: {
    sport: "Langrenn",
    on: "PÅ", off: "AV", liveTitle: "Prepareres nå i Norge", liveNone: "Ingen maskiner er ute akkurat nå.",
    favorites: "Vis eller skjul favoritter", addFav: "Legg til i favoritter", removeFav: "Fjern fra favoritter",
    noFav: "Trykk ☆ på en løype for å legge den her.", favFailed: "Kunne ikke lagre favoritt",
    title: "Skiløyper", find: "Finn langrennsløype, klubb eller sted…", zoomIn: "Zoom inn", zoomOut: "Zoom ut",
    showMine: "Vis alle mine løyper", myPosition: "Min posisjon", searchArea: "Søk i dette området",
    loading: "Henter løyper…", retry: "Feilet, prøv igjen", noHits: "Ingen treff.", showArea: "vis området",
    searchFailed: "Søket feilet", loadFailed: "Kunne ikke hente løyper", noneRadius: "Ingen løyper innenfor radiusen.",
    noneArea: "Ingen løyper i dette området.", inView: "Løyper i kartutsnittet", near: "Løyper ved", away: "km unna",
    lastDay: "km siste døgn", credit: "løyper", legend: ["< 3 t", "< 12 t", "< 24 t", "< 48 t", "< 7 d", "< 15 d", "eldre / ukjent"],
    unknown: "ukjent", now: "Prepareres nå", recent: "Maskin her siste timen", machine: "Maskin", min: "min siden", hours: "t siden", days: "d siden", kinds: {},
  },
};
const LANG_KEY = "skitracks-card-language";
const colour = (iso) => {
  if (!iso) return AGES[AGES.length - 1][1];
  const hours = (Date.now() - Date.parse(iso)) / 36e5;
  return AGES.find((a) => hours < a[0])[1];
};
const ago = (iso, t) => {
  if (!iso) return t.unknown;
  const min = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 6e4));
  if (min < 60) return `${min} ${t.min}`;
  if (min < 48 * 60) return `${Math.round(min / 60)} ${t.hours}`;
  return `${Math.round(min / 1440)} ${t.days}`;
};
// Web Mercator in 0..1 world units
const project = (lat, lon) => {
  const s = Math.sin((lat * Math.PI) / 180);
  return [(lon + 180) / 360, 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)];
};
// "Mon 15:15", with the date once it is more than a week old
const when = (iso, lang) => {
  const date = new Date(iso);
  const old = Date.now() - date > 6 * 864e5;
  return date.toLocaleString(lang === "no" ? "nb-NO" : "en-GB", {
    ...(old ? { day: "numeric", month: "short" } : { weekday: "short" }), hour: "2-digit", minute: "2-digit",
  });
};
// Machines seen from above, nose up (north), 64 x 64. They are turned to the reported heading.
const svg = (body) => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="192" height="192" viewBox="0 0 64 64">${body}</svg>`
);
const box = (x, y, w, h, fill, r = 2) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="#fff" stroke-width="0.9"/>`;
const shape = (d, fill) => `<path d="${d}" fill="${fill}" stroke="#fff" stroke-width="0.9" stroke-linejoin="round"/>`;
// Track belt with cross treads.
const belt = (x, y, w, h) => box(x, y, w, h, "#2b3238", 4) +
  Array.from({ length: Math.floor((h - 4) / 4) }, (_, i) =>
    `<path d="M${x + 1.5} ${y + 4 + i * 4}h${w - 3}" stroke="#6c7880" stroke-width="1.2"/>`).join("");
const ICONS = {
  // 1: snow groomer with front blade, two tracks, cab and rear tiller
  1: svg(
    shape("M7 13 L12 7 Q32 2 52 7 L57 13 L52 14 Q32 9 12 14 Z", "#e8791e") + // blade
    box(29.5, 10, 5, 9, "#8e1b1b", 1) + // blade arm
    belt(12, 16, 12, 32) + belt(40, 16, 12, 32) +
    box(20, 18, 24, 27, "#b92a25", 4) + // body
    box(24, 23, 16, 15, "#e0463c", 3) + // cab roof
    box(26.5, 25, 11, 4.5, "#bfe6ff", 1) + // windscreen
    `<circle cx="32" cy="34" r="2.2" fill="#ffb300"/>` + // beacon
    box(30, 45, 4, 9, "#8e1b1b", 1) + // tiller arm
    box(14, 52, 36, 3.5, "#b92a25", 1) +
    box(12, 49, 7, 11, "#8e1b1b") + box(45, 49, 7, 11, "#8e1b1b")
  ),
  // 2: snowmobile with two skis and one belt
  2: svg(
    box(15, 6, 5, 22, "#e8791e", 2.5) + box(44, 6, 5, 22, "#e8791e", 2.5) +
    box(18, 19, 28, 3, "#2b3238", 1) + belt(24, 32, 16, 27) +
    shape("M32 9 Q42 12 42 26 L39 48 H25 L22 26 Q22 12 32 9 Z", "#e0463c") +
    shape("M26 22 Q32 17 38 22 L36 27 H28 Z", "#bfe6ff") +
    box(19, 29, 26, 3, "#2b3238", 1) + box(28, 36, 8, 14, "#2b3238", 3)
  ),
  // 3: ATV with four wheels
  3: svg(
    box(12, 10, 11, 18, "#2b3238", 4) + box(41, 10, 11, 18, "#2b3238", 4) +
    box(12, 37, 11, 18, "#2b3238", 4) + box(41, 37, 11, 18, "#2b3238", 4) +
    shape("M24 10 H40 L45 22 L39 30 L45 44 L40 54 H24 L19 44 L25 30 L19 22 Z", "#e0463c") +
    box(17, 22, 30, 3, "#2b3238", 1) + box(27, 33, 10, 14, "#2b3238", 3)
  ),
};
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

const STYLE = `
  ha-card{overflow:hidden}
  .head{display:flex;gap:8px;align-items:center;padding:12px 16px}
  .heading{flex:1;min-width:0}
  .title{font-size:1.2em;font-weight:600}
  select,button{font:inherit;color:var(--primary-text-color);background:var(--card-background-color);
    border:1px solid var(--divider-color);border-radius:8px;padding:4px 10px;cursor:pointer}
  .map{position:relative;touch-action:none;cursor:grab;background:#e8eef0;overflow:hidden}
  canvas{position:absolute;inset:0;width:100%;height:100%}
  .zoom{position:absolute;right:8px;top:8px;display:flex;flex-direction:column;gap:4px}
  .zoom button{width:34px;height:34px;padding:0;background:#13222a;color:#fff;border:0;font-size:18px}
  .credit{position:absolute;right:0;bottom:0;font-size:10px;padding:1px 4px;background:#fffc;color:#333}
  .legend{display:flex;flex-wrap:wrap;gap:4px 12px;padding:8px 16px;font-size:.8em}
  .legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px}
  .list{max-height:320px;overflow:auto}
  .row{display:flex;gap:10px;align-items:center;padding:8px 16px;border-top:1px solid var(--divider-color);cursor:pointer}
  .row.sel{background:var(--secondary-background-color)}
  .dot{width:12px;height:12px;border-radius:50%;flex:none}
  .name{flex:1;min-width:0}
  .sub{font-size:.8em;color:var(--secondary-text-color)}
  .right{text-align:right;white-space:nowrap}
  .msg{padding:16px}
  .livehead{display:flex;gap:8px;align-items:center;padding:10px 16px;border-top:1px solid var(--divider-color)}
  .livehead span{flex:1;font-weight:600}
  .find{position:relative;padding:0 16px 10px}
  .find input{box-sizing:border-box;width:100%;font:inherit;color:var(--primary-text-color);
    background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:8px 12px}
  .hits{position:absolute;left:16px;right:16px;top:100%;z-index:2;max-height:300px;overflow:auto;
    background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;box-shadow:0 4px 12px #0006}
  .hits .row:first-child{border-top:0}
  .here{position:absolute;left:50%;top:8px;transform:translateX(-50%);background:#13222a;color:#fff;border:0;white-space:nowrap}
  .lang{display:flex;gap:2px;padding:2px;border:1px solid var(--divider-color);border-radius:999px;flex:none}
  .lang button{border:0;border-radius:999px;background:transparent;padding:3px 12px;font-size:.85em;font-weight:600}
  .lang button[aria-pressed="true"]{background:var(--primary-color,#03a9f4);color:var(--text-primary-color,#fff);cursor:default}
  .live{font-size:.8em;font-weight:600;color:#2e9d3a}
  .live.recent{color:#d08a00}
  .findrow{display:flex;gap:8px}
  .findrow button{flex:none;width:40px;font-size:18px;color:var(--secondary-text-color)}
  button.on,.star.on{color:#f5a800}
  .favs{display:flex;flex-wrap:wrap;gap:6px;padding:0 16px 10px;align-items:center}
  .chip{display:flex;gap:6px;align-items:center;border-radius:999px;font-size:.9em}
  .chip .dot{width:10px;height:10px}
  .chip img{width:18px;height:18px}
  .chip.sel{border-color:var(--primary-color,#03a9f4);box-shadow:0 0 0 1px var(--primary-color,#03a9f4)}
  .star{border:0;background:transparent;font-size:22px;line-height:1;padding:4px;color:var(--secondary-text-color);flex:none}
  [hidden]{display:none!important}
`;

class SkitracksCard extends HTMLElement {
  setConfig(config) {
    this._config = { height: 420, show_list: true, ...config };
    this._entry = config.entry_id;
    if (this.shadowRoot) {
      this.shadowRoot.innerHTML = "";
      this._built = false;
      this._data = this._browse = this._hit = this._selected = this._view = null;
      this._fetched = 0;
    }
  }

  get _lang() {
    let saved;
    try { saved = localStorage.getItem(LANG_KEY); } catch { /* private mode */ }
    const wanted = saved || this._config.language || (/^(nb|nn|no)/.test(this._hass?.language) ? "no" : "en");
    return wanted === "no" ? "no" : "en";
  }

  get _t() { return TEXT[this._lang]; }

  _setLanguage(code) {
    if (code === this._lang) return;
    try { localStorage.setItem(LANG_KEY, code); } catch { return; }
    this._observer?.disconnect();
    this.shadowRoot.innerHTML = "";
    this._build();
    this._setTitle();
    this._renderList();
    this._renderFavorites();
    this._renderLive();
    this._draw();
  }

  _setTitle() {
    const hit = this._hit;
    this._title.textContent = this._browse
      ? (hit ? (hit.kind === "place" ? `${this._t.near} ${hit.name}` : hit.name) : this._t.inView)
      : this._config.title || this._data?.title || this._t.title;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    if (Date.now() - (this._fetched || 0) > 60000) this._load();
  }

  getCardSize() { return 10; }
  static getStubConfig() { return {}; }

  connectedCallback() {
    this._timer = setInterval(() => this._hass && this._load(), 60000);
    this._observer?.observe(this._map);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._observer?.disconnect();
  }

  _build() {
    this._built = true;
    const root = this.shadowRoot || this.attachShadow({ mode: "open" });
    this._tiles = this._tiles || new Map();
    root.append(el("style", "", STYLE));
    const card = el("ha-card");
    const head = el("div", "head");
    this._title = el("div", "title", this._config.title || this._t.title);
    this._picker = el("select");
    this._picker.hidden = true;
    this._picker.addEventListener("change", () => {
      this._entry = this._picker.value;
      this._data = this._browse = this._hit = this._selected = null;
      this._here_btn.hidden = true;
      this._load();
    });
    const language = el("div", "lang");
    language.setAttribute("role", "group");
    language.setAttribute("aria-label", "Language / Språk");
    for (const [code, label, name] of [["en", "EN", "English"], ["no", "NO", "Norsk"]]) {
      const pill = el("button", "", label);
      pill.title = name;
      pill.setAttribute("aria-pressed", String(this._lang === code));
      pill.addEventListener("click", () => this._setLanguage(code));
      language.append(pill);
    }
    const heading = el("div", "heading");
    heading.append(this._title, el("div", "sub", this._t.sport));
    head.append(heading, this._picker, language);
    if (this._entries) this._fillPicker();

    const find = el("div", "find");
    this._input = el("input");
    this._input.type = "search";
    this._input.placeholder = this._t.find;
    this._hits = el("div", "hits");
    this._hits.hidden = true;
    this._input.addEventListener("input", () => {
      clearTimeout(this._typing);
      this._typing = setTimeout(() => this._search(), 400);
    });
    this._input.addEventListener("keydown", (e) => {
      if (e.key === "Escape") this._hits.hidden = true;
      if (e.key === "Enter") { clearTimeout(this._typing); this._search(); }
    });
    const star = el("button", "", "★");
    star.title = this._t.favorites;
    star.setAttribute("aria-pressed", String(this._favShown));
    star.classList.toggle("on", this._favShown);
    star.addEventListener("click", () => {
      try { localStorage.setItem(FAV_KEY, this._favShown ? "0" : "1"); } catch { /* private mode */ }
      star.classList.toggle("on", this._favShown);
      star.setAttribute("aria-pressed", String(this._favShown));
      this._renderFavorites();
    });
    const findRow = el("div", "findrow");
    findRow.append(this._input, star);
    find.append(findRow, this._hits);
    this._favs = el("div", "favs");
    this._favs.hidden = true;

    this._map = el("div", "map");
    this._map.style.height = `${this._config.height}px`;
    this._canvas = el("canvas");
    const zoom = el("div", "zoom");
    for (const [text, label, action] of [
      ["+", this._t.zoomIn, () => this._zoomBy(1)],
      ["−", this._t.zoomOut, () => this._zoomBy(-1)],
      ["⌂", this._t.showMine, () => this._home()],
      ["◎", this._t.myPosition, () => this._locate()],
    ]) {
      const button = el("button", "", text);
      button.title = label;
      button.addEventListener("pointerdown", (e) => e.stopPropagation());
      button.addEventListener("click", action);
      zoom.append(button);
    }
    this._here_btn = el("button", "here", this._t.searchArea);
    this._here_btn.hidden = true;
    this._here_btn.addEventListener("pointerdown", (e) => e.stopPropagation());
    this._here_btn.addEventListener("click", () => this._searchHere());
    this._map.append(this._canvas, zoom, this._here_btn, el("div", "credit", `© Kartverket · ${this._t.credit}: ViaTracks`));

    const legend = el("div", "legend");
    for (const [i, [, hex]] of AGES.entries()) {
      const item = el("span");
      const dot = el("i");
      dot.style.background = hex;
      item.append(dot, this._t.legend[i]);
      legend.append(item);
    }
    this._list = el("div", "list");
    this._list.hidden = !this._config.show_list;
    this._liveHead = el("div", "livehead");
    this._liveHead.hidden = !this._config.show_list;
    const toggle = el("div", "lang");
    toggle.setAttribute("role", "group");
    toggle.setAttribute("aria-label", this._t.liveTitle);
    this._livePills = [true, false].map((on) => {
      const pill = el("button", "", on ? this._t.on : this._t.off);
      pill.addEventListener("click", () => {
        try { localStorage.setItem(LIVE_KEY, on ? "1" : "0"); } catch { return; }
        this._renderLive();
        this._loadLive();
      });
      toggle.append(pill);
      return pill;
    });
    this._liveText = el("span");
    this._liveHead.append(this._liveText, toggle);
    this._liveList = el("div", "list");
    card.append(head, find, this._favs, this._map, legend, this._list, this._liveHead, this._liveList);
    this._renderLive();
    root.append(card);
    this._drag();
    this._observer = new ResizeObserver(() => {
      if (!this._view && this._data) this._fit(this._nearest());
      else this._draw();
    });
    this._observer.observe(this._map);
  }

  async _load() {
    this._fetched = Date.now();
    try {
      const entries = await this._hass.callWS({ type: "skitracks/entries" });
      if (!entries.some((e) => e.entry_id === this._entry)) this._entry = entries[0]?.entry_id;
      this._entries = entries;
      this._fillPicker();
      this._loadFavorites();
      this._loadLive();
      const first = !this._data;
      const data = await this._hass.callWS({ type: "skitracks/data", entry_id: this._entry });
      const moved = this._data && this._data.center.join() !== data.center.join();
      this._data = data;
      this._setTitle();
      if (this._browse) return this._renderList();
      if (first || moved) this._fit(this._nearest()); else this._draw();
      this._renderList();
    } catch (err) {
      this._list.hidden = false;
      this._list.replaceChildren(el("div", "msg", `${this._t.loadFailed}: ${err.message || err.code}`));
    }
  }

  get _liveOpen() {
    try { return localStorage.getItem(LIVE_KEY) === "1"; } catch { return false; }
  }

  // Only fetched while switched on, since it looks up every working machine.
  async _loadLive() {
    if (!this._config.show_list || !this._liveOpen || this._liveBusy) return;
    this._liveBusy = true;
    try {
      this._live = await this._hass.callWS({ type: "skitracks/live", entry_id: this._entry });
      this._liveError = null;
    } catch (err) {
      this._liveError = err.message || err.code;
    } finally {
      this._liveBusy = false;
    }
    this._renderLive();
  }

  _renderLive() {
    const open = this._liveOpen;
    const count = open && this._live ? ` (${this._live.length})` : "";
    this._liveText.textContent = `${this._t.liveTitle}${count}`;
    this._livePills.forEach((pill, i) => pill.setAttribute("aria-pressed", String(open === (i === 0))));
    this._liveList.hidden = !open || !this._config.show_list;
    if (!open) return;
    if (!this._live) {
      const text = this._liveError ? `${this._t.loadFailed}: ${this._liveError}` : this._t.loading;
      this._liveList.replaceChildren(el("div", "msg", text));
      return;
    }
    const rows = this._live.map((n) => {
      const row = el("div", "row");
      const dot = el("div", "dot");
      dot.style.background = colour(n.last_groomed);
      const name = el("div", "name");
      name.append(el("div", "", n.name), el("div", "sub", [n.club, `${n.distance_km} ${this._t.away}`].filter(Boolean).join(" · ")));
      const right = el("div", "right");
      right.append(el("div", "live", `● ${ago(n.machine.seen, this._t)}`), el("div", "sub", `${n.groomed_24h_km} / ${n.total_km} ${this._t.lastDay}`));
      row.append(dot, name, right);
      row.addEventListener("click", async () => {
        await this._open(n);
        this._map.scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
      return row;
    });
    this._liveList.replaceChildren(...(rows.length ? rows : [el("div", "msg", this._t.liveNone)]));
  }

  get _favShown() {
    try { return localStorage.getItem(FAV_KEY) !== "0"; } catch { return true; }
  }

  async _loadFavorites() {
    const changes = this._favChanges || 0;
    try {
      const list = await this._hass.callWS({ type: "skitracks/favorites" });
      if (changes !== (this._favChanges || 0)) return; // a star was tapped meanwhile
      this._favorites = list;
    } catch { return; } // the map still works without them
    this._renderFavorites();
    this._renderList();
  }

  _isFavorite(id) { return (this._favorites || []).some((f) => f.id === id); }

  async _toggleFavorite(n) {
    const favorite = !this._isFavorite(n.id);
    this._favChanges = (this._favChanges || 0) + 1;
    const change = this._favChanges;
    const before = this._favorites || [];
    this._favorites = favorite
      ? [...before, { id: n.id, name: n.name, lat: n.lat, lon: n.lon, last_groomed: n.last_groomed, machine: n.machine }]
      : before.filter((f) => f.id !== n.id);
    this._renderFavorites();
    this._renderList();
    try {
      const list = await this._hass.callWS({
        type: "skitracks/favorites/set", favorite, network_id: n.id, name: n.name, lat: n.lat, lon: n.lon,
      });
      if (change === this._favChanges) this._favorites = list;
    } catch (err) {
      this._favorites = before;
      this._renderList();
      this._renderFavorites();
      this._favs.hidden = false;
      this._favs.append(el("span", "sub", `${this._t.favFailed}: ${err.message || err.code}`));
      return;
    }
    this._renderFavorites();
    this._renderList();
  }

  _renderFavorites() {
    if (!this._favs) return;
    this._favs.hidden = !this._favShown || !this._favorites;
    const chips = (this._favorites || []).map((f) => {
      const chip = el("button", `chip${f.id === this._selected ? " sel" : ""}`);
      const dot = el("span", "dot");
      dot.style.background = colour(f.last_groomed);
      chip.append(dot, f.name);
      chip.title = `${ago(f.last_groomed, this._t)}`;
      if (f.machine?.state === "active") {
        const img = el("img");
        img.src = ICONS[1];
        img.alt = this._t.now;
        chip.title = this._t.now;
        chip.append(img);
      }
      chip.addEventListener("click", () => this._open(f));
      return chip;
    });
    this._favs.replaceChildren(...(chips.length ? chips : [el("span", "sub", this._t.noFav)]));
  }

  _fillPicker() {
    if (this._entries.length < 2 || this._config.entry_id) return;
    this._picker.hidden = false;
    this._picker.replaceChildren(...this._entries.map((e) => new Option(e.title, e.entry_id)));
    this._picker.value = this._entry;
  }

  get _shown() { return this._browse || this._data; }

  _home() {
    this._browse = this._hit = this._selected = null;
    this._here_btn.hidden = true;
    this._hits.hidden = true;
    this._input.value = "";
    this._setTitle();
    this._fit();
    this._renderList();
    this._renderFavorites();
  }

  async _search() {
    const query = this._input.value.trim();
    if (query.length < 2) { this._hits.hidden = true; return; }
    const show = (nodes) => { this._hits.replaceChildren(...nodes); this._hits.hidden = false; };
    try {
      const hits = await this._hass.callWS({ type: "skitracks/search", query, entry_id: this._entry });
      if (query !== this._input.value.trim()) return; // a newer search is on its way
      if (!hits.length) return show([el("div", "msg", this._t.noHits)]);
      show(hits.map((hit) => {
        const row = el("div", "row");
        const dot = el("div", "dot");
        const isPlace = hit.kind === "place";
        dot.style.background = isPlace ? "var(--primary-text-color)" : colour(hit.last_groomed);
        if (isPlace) dot.style.borderRadius = "2px";
        const name = el("div", "name");
        name.append(el("div", "", hit.name), el("div", "sub", `${isPlace ? this._placeText(hit.place) : hit.place} · ${hit.distance_km} ${this._t.away}`));
        row.append(dot, name, el("div", "right sub", isPlace ? this._t.showArea : ago(hit.last_groomed, this._t)));
        row.addEventListener("click", () => this._open(hit));
        return row;
      }));
    } catch (err) {
      show([el("div", "msg", `${this._t.searchFailed}: ${err.message || err.code}`)]);
    }
  }

  // "By, Lillehammer": translate the kind, keep the municipality.
  _placeText(text) {
    const [kind, ...rest] = text.split(", ");
    return [this._t.kinds[kind] || kind, ...rest].join(", ");
  }

  async _open(hit) {
    this._hits.hidden = true;
    this._input.value = hit.name;
    const [lat, lon] = [hit.lat, hit.lon];
    await this._loadArea({ min_lat: lat - 0.05, max_lat: lat + 0.05, min_lon: lon - 0.1, max_lon: lon + 0.1 }, hit);
  }

  async _searchHere() {
    const v = this._view;
    const world = 256 * 2 ** v.z;
    const dx = this._map.clientWidth / 2 / world, dy = this._map.clientHeight / 2 / world;
    const lat = (y) => (Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180) / Math.PI;
    const lon = (x) => x * 360 - 180;
    await this._loadArea({ min_lat: lat(v.y + dy), max_lat: lat(v.y - dy), min_lon: lon(v.x - dx), max_lon: lon(v.x + dx) });
  }

  async _loadArea(box, hit) {
    this._here_btn.hidden = false;
    this._here_btn.textContent = this._t.loading;
    this._here_btn.disabled = true;
    try {
      this._browse = await this._hass.callWS({ type: "skitracks/area", entry_id: this._entry, ...box });
      this._selected = null;
      const found = hit && (hit.kind === "place" ? null : this._browse.networks.find((n) => n.id === hit.id));
      if (hit?.kind === "place") {
        // Nearest to the place first, and open zoomed on the closest one.
        const gap = (n) => Math.hypot(n.lat - hit.lat, (n.lon - hit.lon) * Math.cos((hit.lat * Math.PI) / 180));
        this._browse.networks.sort((a, b) => gap(a) - gap(b));
        const [x, y] = project(hit.lat, hit.lon);
        this._view = { x, y, z: 11 };
        this._draw();
      } else if (found) {
        this._selected = found.id;
        // Put the chosen track first in the list.
        this._browse.networks.sort((a, b) => (b === found) - (a === found));
        this._fit(found);
      } else if (hit) {
        const [x, y] = project(hit.lat, hit.lon);
        this._view = { x, y, z: 12 };
        this._draw();
      } else {
        this._draw();
      }
      this._hit = hit;
      this._renderFavorites();
      this._setTitle();
      this._here_btn.hidden = true;
      this._renderList();
    } catch (err) {
      this._here_btn.textContent = this._t.retry;
      return;
    } finally {
      this._here_btn.disabled = false;
    }
    this._here_btn.textContent = this._t.searchArea;
  }

  // Offer a new lookup once the user has moved the map themselves.
  _moved() {
    this._hits.hidden = true;
    if (this._view && this._view.z >= 9) {
      this._here_btn.textContent = this._t.searchArea;
      this._here_btn.hidden = false;
    } else {
      this._here_btn.hidden = true;
    }
  }

  _renderList() {
    if (!this._config.show_list || !this._shown) return;
    const rows = this._shown.networks.map((n) => {
      const row = el("div", `row${n.id === this._selected ? " sel" : ""}`);
      const dot = el("div", "dot");
      dot.style.background = colour(n.last_groomed);
      const name = el("div", "name");
      name.append(el("div", "", n.name), el("div", "sub", [n.club, `${n.distance_km} ${this._t.away}`].filter(Boolean).join(" · ")));
      if (n.machine) {
        const active = n.machine.state === "active";
        name.append(el("div", active ? "live" : "live recent",
          `● ${active ? this._t.now : this._t.recent} (${ago(n.machine.seen, this._t)})`));
      }
      const right = el("div", "right");
      const groomed = n.last_groomed ? `${ago(n.last_groomed, this._t)} · ${when(n.last_groomed, this._lang)}` : this._t.unknown;
      right.append(el("div", "", groomed), el("div", "sub", `${n.groomed_24h_km} / ${n.total_km} ${this._t.lastDay}`));
      const fav = this._isFavorite(n.id);
      const star = el("button", `star${fav ? " on" : ""}`, fav ? "★" : "☆");
      star.title = fav ? this._t.removeFav : this._t.addFav;
      star.setAttribute("aria-label", `${star.title}: ${n.name}`);
      star.addEventListener("click", (e) => { e.stopPropagation(); this._toggleFavorite(n); });
      row.append(dot, name, right, star);
      row.addEventListener("click", () => {
        this._selected = this._selected === n.id ? null : n.id;
        if (this._selected) {
          this._fit(n);
          this._map.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
        this._draw();
        this._renderList();
        this._renderFavorites();
      });
      return row;
    });
    this._list.replaceChildren(...(rows.length ? rows : [el("div", "msg", this._browse ? this._t.noneArea : this._t.noneRadius)]));
  }

  _nearest() {
    return this._data.networks.find((n) => n.runs.length);
  }

  _fit(network) {
    const width = this._map.clientWidth, height = this._map.clientHeight;
    if (!width || !this._shown) return;
    const list = network ? [network] : this._shown.networks;
    let points = list.flatMap((n) => n.runs.flatMap((r) => r.p));
    if (!points.length) points = [this._shown.center];
    let x0 = 1, x1 = 0, y0 = 1, y1 = 0;
    for (const [lat, lon] of points) {
      const [x, y] = project(lat, lon);
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    const z = Math.log2(Math.min(width / (x1 - x0 || 1e-9), height / (y1 - y0 || 1e-9)) / 256) - 0.1;
    this._view = { x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: Math.max(4, Math.min(15, z)) };
    this._draw();
  }

  _zoomBy(delta, px, py) {
    const v = this._view;
    if (!v) return;
    const z = Math.max(4, Math.min(17, v.z + delta));
    const dx = (px ?? this._map.clientWidth / 2) - this._map.clientWidth / 2;
    const dy = (py ?? this._map.clientHeight / 2) - this._map.clientHeight / 2;
    const before = 256 * 2 ** v.z, after = 256 * 2 ** z;
    v.x += dx / before - dx / after;
    v.y += dy / before - dy / after;
    v.z = z;
    this._moved();
    this._draw();
  }

  _locate() {
    navigator.geolocation?.getCurrentPosition(({ coords }) => {
      this._here = [coords.latitude, coords.longitude];
      const [x, y] = project(...this._here);
      this._view = { x, y, z: 13 };
      this._moved();
      this._draw();
    });
  }

  _drag() {
    const pointers = new Map();
    let pinch = 0;
    const map = this._map;
    map.addEventListener("pointerdown", (e) => {
      map.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, [e.clientX, e.clientY]);
      pinch = 0;
    });
    map.addEventListener("pointermove", (e) => {
      const last = pointers.get(e.pointerId);
      if (!last || !this._view) return;
      pointers.set(e.pointerId, [e.clientX, e.clientY]);
      if (pointers.size === 1) {
        const world = 256 * 2 ** this._view.z;
        this._view.x -= (e.clientX - last[0]) / world;
        this._view.y -= (e.clientY - last[1]) / world;
        if (e.clientX !== last[0] || e.clientY !== last[1]) this._moved();
        this._draw();
      } else {
        const [a, b] = [...pointers.values()];
        const dist = Math.hypot(a[0] - b[0], a[1] - b[1]);
        const box = map.getBoundingClientRect();
        if (pinch) this._zoomBy(Math.log2(dist / pinch), (a[0] + b[0]) / 2 - box.left, (a[1] + b[1]) / 2 - box.top);
        pinch = dist;
      }
    });
    const end = (e) => { pointers.delete(e.pointerId); pinch = 0; };
    map.addEventListener("pointerup", end);
    map.addEventListener("pointercancel", end);
    map.addEventListener("dblclick", (e) => {
      const box = map.getBoundingClientRect();
      this._zoomBy(1, e.clientX - box.left, e.clientY - box.top);
    });
    // Ctrl/⌘ + wheel zooms, so plain scrolling still scrolls the dashboard.
    map.addEventListener("wheel", (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const box = map.getBoundingClientRect();
      this._zoomBy(-e.deltaY / 100, e.clientX - box.left, e.clientY - box.top);
    }, { passive: false });
  }

  _icon(type) {
    const key = ICONS[type] ? type : 1;
    this._icons = this._icons || {};
    if (!this._icons[key]) {
      const img = new Image();
      img.onload = () => this._draw();
      img.src = ICONS[key];
      this._icons[key] = img;
    }
    return this._icons[key];
  }

  _tile(z, x, y) {
    const key = `${z}/${x}/${y}`;
    let img = this._tiles.get(key);
    if (!img) {
      img = new Image();
      img.onload = () => this._draw();
      img.src = TILES.replace("{z}", z).replace("{x}", x).replace("{y}", y);
      this._tiles.set(key, img);
      if (this._tiles.size > 300) this._tiles.delete(this._tiles.keys().next().value);
    }
    return img;
  }

  _draw() {
    if (this._pending) return;
    this._pending = requestAnimationFrame(() => {
      this._pending = 0;
      this._paint();
    });
  }

  _paint() {
    const v = this._view;
    const width = this._map.clientWidth, height = this._map.clientHeight;
    if (!v || !width || !this._shown) return;
    const ratio = window.devicePixelRatio || 1;
    this._canvas.width = width * ratio;
    this._canvas.height = height * ratio;
    const g = this._canvas.getContext("2d");
    g.scale(ratio, ratio);
    const world = 256 * 2 ** v.z;
    const screen = (lat, lon) => {
      const [x, y] = project(lat, lon);
      return [(x - v.x) * world + width / 2, (y - v.y) * world + height / 2];
    };

    const tz = Math.round(v.z), n = 2 ** tz, size = world / n;
    const left = v.x * world - width / 2, top = v.y * world - height / 2;
    for (let x = Math.floor(left / size); x * size < left + width; x++) {
      for (let y = Math.floor(top / size); y * size < top + height; y++) {
        if (x < 0 || y < 0 || x >= n || y >= n) continue;
        const img = this._tile(tz, x, y);
        if (img.complete && img.naturalWidth) g.drawImage(img, x * size - left, y * size - top, size + 0.5, size + 0.5);
      }
    }

    g.lineJoin = g.lineCap = "round";
    const stroke = (run, style, lineWidth) => {
      g.strokeStyle = style;
      g.lineWidth = lineWidth;
      g.beginPath();
      run.p.forEach(([lat, lon], i) => g[i ? "lineTo" : "moveTo"](...screen(lat, lon)));
      g.stroke();
    };
    // Oldest first, so freshly groomed tracks end up on top.
    const runs = this._shown.networks
      .flatMap((net) => net.runs.map((r) => ({ ...r, sel: net.id === this._selected })))
      .sort((a, b) => (a.sel - b.sel) || (Date.parse(a.t) || 0) - (Date.parse(b.t) || 0));
    const thick = Math.max(3.5, Math.min(6, v.z - 8));
    const chosen = runs.filter((r) => r.sel);
    const others = chosen.length ? runs.filter((r) => !r.sel) : runs;
    g.globalAlpha = chosen.length ? 0.3 : 1;
    for (const run of others) stroke(run, "#fff", thick + 2);
    for (const run of others) stroke(run, colour(run.t), thick);
    g.globalAlpha = 1;
    // A yellow halo and dark edge around the chosen track.
    for (const run of chosen) stroke(run, "rgba(255,235,59,0.75)", thick + 12);
    for (const run of chosen) stroke(run, "#13222a", thick + 4);
    for (const run of chosen) stroke(run, colour(run.t), thick + 1);

    const dot = (lat, lon, fill, radius) => {
      const [x, y] = screen(lat, lon);
      g.fillStyle = fill;
      g.strokeStyle = "#fff";
      g.lineWidth = 2;
      g.beginPath();
      g.arc(x, y, radius, 0, 2 * Math.PI);
      g.fill();
      g.stroke();
      return [x, y];
    };
    for (const machine of this._shown.groomers) {
      const active = machine.state === "active";
      const [x, y] = screen(machine.lat, machine.lon);
      const icon = this._icon(machine.type);
      // Grows with the zoom so it stays in proportion to the tracks.
      const size = Math.max(24, Math.min(46, 24 + (v.z - 12) * 5));
      g.save();
      g.translate(x, y);
      g.scale(size / 66, size / 66);
      g.rotate(((machine.course || 0) * Math.PI) / 180);
      if (active) { // work lights in front of a machine that is out now
        const beam = g.createRadialGradient(0, -26, 2, 0, -26, 46);
        beam.addColorStop(0, "rgba(255,160,0,0.7)");
        beam.addColorStop(1, "rgba(255,160,0,0)");
        g.fillStyle = beam;
        g.beginPath();
        g.moveTo(0, -22);
        g.arc(0, -22, 50, -Math.PI * 0.78, -Math.PI * 0.22);
        g.closePath();
        g.fill();
      }
      g.globalAlpha = active ? 1 : 0.9; // slightly faded once it has stopped reporting
      g.shadowColor = "rgba(0,0,0,0.45)";
      g.shadowBlur = 5;
      if (icon.complete && icon.naturalWidth) g.drawImage(icon, -33, -33, 66, 66);
      g.restore();
      const label = `${machine.name || this._t.machine} · ${ago(machine.seen, this._t)}`;
      g.font = "11px sans-serif";
      const half = g.measureText(label).width / 2 + 4;
      g.fillStyle = "#13222a";
      g.fillRect(x - half, y + size / 2 + 4, half * 2, 16);
      g.fillStyle = "#fff";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText(label, x, y + size / 2 + 12);
    }
    dot(...this._shown.center, "#e53935", 6);
    if (this._here) dot(...this._here, "#1e88e5", 6);
  }
}

if (!customElements.get(TAG)) {
  customElements.define(TAG, SkitracksCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: TAG, name: "Skitracks", description: "Groomed ski tracks on a map" });
}
})();
