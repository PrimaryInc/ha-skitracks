/* Skitracks card: groomed cross-country tracks on a Kartverket map. No dependencies. */
(() => {
const TAG = "skitracks-card";
const TILES = "https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/{z}/{y}/{x}.png";
// Same age scale as Skiappen: [max hours, colour, label]
const AGES = [
  [3, "#45F010", "< 3 t"], [12, "#009F10", "< 12 t"], [24, "#FDD800", "< 24 t"],
  [48, "#EDB000", "< 48 t"], [168, "#3AA0FF", "< 7 d"], [360, "#7570B3", "< 15 d"],
  [Infinity, "#666666", "eldre / ukjent"],
];
const colour = (iso) => {
  if (!iso) return AGES[AGES.length - 1][1];
  const hours = (Date.now() - Date.parse(iso)) / 36e5;
  return AGES.find((a) => hours < a[0])[1];
};
const ago = (iso) => {
  if (!iso) return "ukjent";
  const min = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 6e4));
  if (min < 60) return `${min} min siden`;
  if (min < 48 * 60) return `${Math.round(min / 60)} t siden`;
  return `${Math.round(min / 1440)} d siden`;
};
// Web Mercator in 0..1 world units
const project = (lat, lon) => {
  const s = Math.sin((lat * Math.PI) / 180);
  return [(lon + 180) / 360, 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)];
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
  .title{flex:1;font-size:1.2em;font-weight:600}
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
`;

class SkitracksCard extends HTMLElement {
  setConfig(config) {
    this._config = { height: 420, show_list: true, ...config };
    this._entry = config.entry_id;
    if (this.shadowRoot) { this.shadowRoot.innerHTML = ""; this._built = false; this._data = null; this._fetched = 0; }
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
    this._title = el("div", "title", this._config.title || "Skiløyper");
    this._picker = el("select");
    this._picker.hidden = true;
    this._picker.addEventListener("change", () => {
      this._entry = this._picker.value;
      this._data = null;
      this._load();
    });
    head.append(this._title, this._picker);

    this._map = el("div", "map");
    this._map.style.height = `${this._config.height}px`;
    this._canvas = el("canvas");
    const zoom = el("div", "zoom");
    for (const [text, label, action] of [
      ["+", "Zoom inn", () => this._zoomBy(1)],
      ["−", "Zoom ut", () => this._zoomBy(-1)],
      ["⌂", "Vis alle løyper", () => { this._selected = null; this._fit(); this._renderList(); }],
      ["◎", "Min posisjon", () => this._locate()],
    ]) {
      const button = el("button", "", text);
      button.title = label;
      button.addEventListener("pointerdown", (e) => e.stopPropagation());
      button.addEventListener("click", action);
      zoom.append(button);
    }
    this._map.append(this._canvas, zoom, el("div", "credit", "© Kartverket · løyper: ViaTracks"));

    const legend = el("div", "legend");
    for (const [, hex, text] of AGES) {
      const item = el("span");
      const dot = el("i");
      dot.style.background = hex;
      item.append(dot, text);
      legend.append(item);
    }
    this._list = el("div", "list");
    this._list.hidden = !this._config.show_list;
    card.append(head, this._map, legend, this._list);
    root.append(card);
    this._drag();
    this._observer = new ResizeObserver(() => {
      if (!this._view && this._data) this._fit();
      else this._draw();
    });
    this._observer.observe(this._map);
  }

  async _load() {
    this._fetched = Date.now();
    try {
      const entries = await this._hass.callWS({ type: "skitracks/entries" });
      if (!entries.some((e) => e.entry_id === this._entry)) this._entry = entries[0]?.entry_id;
      if (entries.length > 1 && !this._config.entry_id) {
        this._picker.hidden = false;
        this._picker.replaceChildren(...entries.map((e) => new Option(e.title, e.entry_id)));
        this._picker.value = this._entry;
      }
      const first = !this._data;
      const data = await this._hass.callWS({ type: "skitracks/data", entry_id: this._entry });
      const moved = this._data && this._data.center.join() !== data.center.join();
      this._data = data;
      this._title.textContent = this._config.title || data.title;
      if (first || moved) this._fit(); else this._draw();
      this._renderList();
    } catch (err) {
      this._list.hidden = false;
      this._list.replaceChildren(el("div", "msg", `Kunne ikke hente løyper: ${err.message || err.code}`));
    }
  }

  _renderList() {
    if (!this._config.show_list || !this._data) return;
    const rows = this._data.networks.map((n) => {
      const row = el("div", `row${n.id === this._selected ? " sel" : ""}`);
      const dot = el("div", "dot");
      dot.style.background = colour(n.last_groomed);
      const name = el("div", "name");
      name.append(el("div", "", n.name), el("div", "sub", [n.club, `${n.distance_km} km unna`].filter(Boolean).join(" · ")));
      const right = el("div", "right");
      right.append(el("div", "", ago(n.last_groomed)), el("div", "sub", `${n.groomed_24h_km} / ${n.total_km} km siste døgn`));
      row.append(dot, name, right);
      row.addEventListener("click", () => {
        this._selected = n.id;
        this._fit(n);
        this._renderList();
      });
      return row;
    });
    this._list.replaceChildren(...(rows.length ? rows : [el("div", "msg", "Ingen løyper innenfor radiusen.")]));
  }

  _fit(network) {
    const width = this._map.clientWidth, height = this._map.clientHeight;
    if (!width || !this._data) return;
    const list = network ? [network] : this._data.networks;
    let points = list.flatMap((n) => n.runs.flatMap((r) => r.p));
    if (!points.length) points = [this._data.center];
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
    this._draw();
  }

  _locate() {
    navigator.geolocation?.getCurrentPosition(({ coords }) => {
      this._here = [coords.latitude, coords.longitude];
      const [x, y] = project(...this._here);
      this._view = { x, y, z: 13 };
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
    if (!v || !width || !this._data) return;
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
    const runs = this._data.networks
      .flatMap((net) => net.runs.map((r) => ({ ...r, sel: net.id === this._selected })))
      .sort((a, b) => (Date.parse(a.t) || 0) - (Date.parse(b.t) || 0));
    const thick = Math.max(2, Math.min(5, v.z - 9));
    for (const run of runs) stroke(run, run.sel ? "#13222a" : "#fff", thick + (run.sel ? 3 : 2));
    for (const run of runs) stroke(run, colour(run.t), thick);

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
    for (const machine of this._data.groomers) {
      const [x, y] = dot(machine.lat, machine.lon, "#13222a", 8);
      g.fillStyle = "#fff";
      g.font = "bold 10px sans-serif";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText("P", x, y);
    }
    dot(...this._data.center, "#e53935", 6);
    if (this._here) dot(...this._here, "#1e88e5", 6);
  }
}

if (!customElements.get(TAG)) {
  customElements.define(TAG, SkitracksCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: TAG, name: "Skitracks", description: "Preparerte skiløyper på kart" });
}
})();
