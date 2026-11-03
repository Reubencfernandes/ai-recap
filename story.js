/* ---------- the recap: a page of full-screen cards you scroll through ---------- */
// Flat pastel cards carry the big type, fluid gradient cards get wilder with your
// usage tier (Base, Push, All-Out), one card turns your year into dithered pixel art,
// and "Save art" / "Save poster" draw a 1080x1920 poster with your stats.

const mixHex = (a, b, k) => {
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const x = rgb(a), y = rgb(b);
  return "#" + x.map((v, i) => Math.round(v + (y[i] - v) * k).toString(16).padStart(2, "0")).join("");
};
const PAL = {
  base:   ["#f4f0dc", "#56c8f0", "#dff36e", "#bfe9ff"],
  push:   ["#3fc3f3", "#ff86a0", "#b7a6ff", "#f4f0dc"],
  allout: ["#c8f562", "#ff6a1a", "#ff6f96", "#ffd84a"],
  sun:    ["#ffe45c", "#ff8a3d", "#fff3d6", "#ff7aa8"],
};
const HEAT = ["#ffd9ef", "#ff7ab8", "#ff4d2e", "#ffd23f"];       // thermal: cool pink to hot yellow
const NIGHT = ["#07071a", "#2a1450", "#ff5fa2", "#fff7d6"];      // stars: sky, horizon, glow, starlight
const NIGHT_TEAL = ["#050b16", "#10314a", "#38e1c6", "#fff7d6"];
const VOLT = ["#04050e", "#1a1158", "#36d4ff", "#fff4b8"];       // electric: night, indigo glow, arc halo, arc core
const pixelPal = c => [mixHex(c, "#ffffff", .82), mixHex(c, "#ffffff", .12), c, mixHex(c, "#140a33", .65)];
const activity = t => t.sessions_only ? t.sessions : t.prompts;
const TIERS = [["Base", PAL.base, .25], ["Push", PAL.push, .6], ["All-Out", PAL.allout, 1]];
const perDay = (tot.prompts || tot.sessions) / Math.max(1, tot.active_days);
const TIER = perDay >= 20 ? 2 : perDay >= 8 ? 1 : 0;
const AMP = TIERS[TIER][2];
const cssFluid = p => `radial-gradient(55% 45% at 25% 20%, ${p[1]}, transparent 70%), radial-gradient(60% 55% at 80% 62%, ${p[2]}, transparent 72%), radial-gradient(50% 40% at 30% 96%, ${p[3]}, transparent 70%), ${p[0]}`;
const sTile = (t, cls = "") => `<span class="s-tile ${cls}" style="--c:${t.color}">${logo(t)}</span>`;
const fitBig = s => `--fs:${Math.min(32, 150 / String(s).length).toFixed(1)}cqw`;

/* Animated backgrounds drawn by one WebGL canvas behind the page. Five styles:
   liquid  - domain-warped noise, after the "Base / Push / All-Out" intensity cards
   thermal - drifting heat blobs through a heat-map palette, like a thermal camera
   pixel   - stepped "staircase" frames flowing out from a solid center, after Wrapped 2024
   stars   - a night sky with twinkling stars, four-point sparkles and a glowing horizon
   volt    - electric arcs crawling across the dark, for the energy card
   Each section on screen is drawn into its own strip (scissor), so two different
   backgrounds can share the screen mid-scroll, and each pattern moves with its section. */
const BG_MODES = { liquid: 0, thermal: 1, pixel: 2, stars: 3, volt: 4 };
function fluid(canvas, res = .5) {  // res: render scale; soft backgrounds don't need full resolution
  const gl = canvas.getContext("webgl", { antialias: false, depth: false, alpha: false });
  if (!gl) return null;
  const vs = "attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }";
  const fs = `
    #ifdef GL_FRAGMENT_PRECISION_HIGH
    precision highp float;
    #else
    precision mediump float;
    #endif
    uniform vec2 uRes; uniform float uTime, uAmp, uMode, uShift; uniform vec3 uC0, uC1, uC2, uC3;
    float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float n(vec2 p) { vec2 i = floor(p), f = fract(p), u = f * f * (3. - 2. * f);
      return mix(mix(h(i), h(i + vec2(1., 0.)), u.x), mix(h(i + vec2(0., 1.)), h(i + vec2(1., 1.)), u.x), u.y); }
    float fbm(vec2 p) { float v = 0., a = .5; for (int i = 0; i < 5; i++) { v += a * n(p); p = p * 2.02 + 17.3; a *= .5; } return v; }

    vec3 liquid(vec2 fc) {
      vec2 uv = fc / uRes.y * 1.6;
      float t = uTime * (.03 + .05 * uAmp), w = 1.5 + 3. * uAmp, e = .18 - .1 * uAmp;
      vec2 q = vec2(fbm(uv + t), fbm(uv + vec2(5.2, 1.3) - t));
      vec2 r = vec2(fbm(uv + w * q + vec2(1.7, 9.2) + t * 1.4), fbm(uv + w * q + vec2(8.3, 2.8) - t * 1.1));
      float f = fbm(uv + w * r);
      vec3 col = uC0;
      col = mix(col, uC1, smoothstep(.35 - e, .35 + e, f));
      col = mix(col, uC2, smoothstep(.55 - e, .55 + e, f + .3 * (r.y - .5)));
      return mix(col, uC3, smoothstep(.72 - e, .72 + e, f * (.6 + q.x)));
    }

    vec3 thermal(vec2 fc) {
      vec2 p = (fc - .5 * uRes) / uRes.y;
      float t = uTime * .16, v = 0.;
      for (int i = 0; i < 5; i++) {
        float k = float(i);
        vec2 c = vec2(sin(t * (.7 + k * .13) + k * 1.7) * .6, cos(t * (.5 + k * .11) + k * 2.3) * .4);
        float r = .26 + .07 * sin(t * 1.3 + k);
        v += exp(-dot(p - c, p - c) / (r * r));
      }
      v = clamp(v * .5 + (fbm(p * 2.2 + t * .6) - .5) * .5 + .12, 0., 1.);
      v = mix(v, floor(v * 8.) / 8., .45);  // the banding of a thermal camera
      vec3 col = mix(uC0, uC1, smoothstep(0., .35, v));
      col = mix(col, uC2, smoothstep(.3, .68, v));
      return mix(col, uC3, smoothstep(.62, .95, v));
    }

    vec3 pixelFrame(vec2 fc) {
      vec2 half_ = .5 * uRes;
      float px = uRes.y / 28.;                                   // block size
      vec2 e = (floor(abs(fc - half_) / px) + .5) * px / half_;  // pixelated, 0 at center, 1 at the edges
      float r = pow(pow(e.x, 2.4) + pow(e.y, 2.4), 1. / 2.4);    // superellipse: thick stepped corners
      float edge = .8 + .025 * sin(uTime * .9);
      if (r < edge) return uC0;
      float k = (r - edge) * 10. - uTime * .55, band = fract(k);
      float g = clamp((r - edge) / .6, 0., 1.);
      vec3 col = mix(uC1, uC2, smoothstep(0., .45, g));
      col = mix(col, uC3, smoothstep(.4, 1., g));
      return col * (.58 + .6 * band);                            // each step lit like a stair
    }

    vec3 stars(vec2 fc) {
      vec2 p = fc / uRes.y;
      float y = fc.y / uRes.y;
      vec3 col = mix(uC1, uC0, smoothstep(0., .6, y));
      float glow = (1. - smoothstep(0., .22, y)) * (.6 + .4 * fbm(vec2(p.x * 3. + uTime * .06, uTime * .12)));
      col = mix(col, uC2, glow);
      vec2 g = p * 70., id = floor(g), f = fract(g) - .5;
      float rnd = h(id);
      if (rnd > .955) {
        vec2 o = (vec2(h(id + 3.1), h(id + 7.7)) - .5) * .6;
        float tw = .45 + .55 * sin(uTime * (1. + rnd * 3.) + rnd * 40.);
        col += uC3 * smoothstep(.16, 0., length(f - o)) * tw;
      }
      vec2 g2 = p * 6., id2 = floor(g2), f2 = fract(g2) - .5;
      float r2 = h(id2 + 11.);
      if (r2 > .72) {
        vec2 d = f2 - (vec2(h(id2 + 1.3), h(id2 + 5.9)) - .5) * .55;
        float tw = pow(.5 + .5 * sin(uTime * (.7 + r2) + r2 * 30.), 3.);
        float s = max(0., 1. - abs(d.x) * 45.) * max(0., 1. - abs(d.y) * 5.5) + max(0., 1. - abs(d.y) * 45.) * max(0., 1. - abs(d.x) * 5.5);
        col += uC3 * s * tw;
      }
      return col;
    }

    vec3 volt(vec2 fc) {
      vec2 p = (fc - .5 * uRes) / uRes.y;
      float t = uTime * .2, px = 1. / uRes.y;
      vec3 col = mix(uC0, uC1, .6 * smoothstep(.95, 0., length(p * vec2(.75, 1.))));
      float calm = mix(.32, 1., max(smoothstep(.2, .6, abs(p.x)), smoothstep(.36, .5, abs(p.y))));  // quieter behind the text
      for (int i = 0; i < 3; i++) {
        float k = float(i), sc = (1.5 + k * .45) * 1.3;
        vec2 q = p * (1.5 + k * .45) + vec2(k * 4.7, -t * (.8 + k * .3));
        vec2 r = q * 1.3 + 1.7 * vec2(fbm(q + t), fbm(q + vec2(3.3, 7.1) - t));
        float e = 2. * px * sc, f = fbm(r) - .5;
        vec2 g = vec2(fbm(r + vec2(e, 0.)) - .5 - f, fbm(r + vec2(0., e)) - .5 - f) / e;
        float d = abs(f) / max(length(g), .3) / (px * sc);           // distance to the arc in pixels, so arcs stay thin
        float pulse = calm * (.55 + .3 * sin(uTime * (.8 + k * .35) + k * 2.1));
        col += uC2 * (3. / (d + 3.)) * .22 * pulse;                  // the halo
        col += uC3 * smoothstep(1.5, .2, d) * .75 * pulse;           // the hot core
      }
      return col;
    }

    void main() {
      vec2 fc = gl_FragCoord.xy;
      fc.y += uShift;  // section-local coordinates, so a pattern scrolls with its section
      vec3 col = uMode < .5 ? liquid(fc) : uMode < 1.5 ? thermal(fc) : uMode < 2.5 ? pixelFrame(fc) : uMode < 3.5 ? stars(fc) : volt(fc);
      col += (h(gl_FragCoord.xy + fract(uTime)) - .5) * .035;
      gl_FragColor = vec4(col, 1.);
    }`;
  const shader = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };
  let prog;
  try {
    prog = gl.createProgram();
    gl.attachShader(prog, shader(gl.VERTEX_SHADER, vs)); gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(prog); gl.useProgram(prog);
  } catch (err) { return null; }
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, "p");
  gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const U = name => gl.getUniformLocation(prog, name);
  const uRes = U("uRes"), uTime = U("uTime"), uAmp = U("uAmp"), uMode = U("uMode"), uShift = U("uShift");
  const uC = [0, 1, 2, 3].map(i => U("uC" + i));
  gl.enable(gl.SCISSOR_TEST);
  return {
    // regions: [{ mode, rgb: [[r,g,b] x4], top, height }] with top/height in CSS pixels of the viewport
    draw(t, regions) {
      const s = Math.min(devicePixelRatio || 1, 2) * res;
      const w = Math.round(canvas.clientWidth * s), hgt = Math.round(canvas.clientHeight * s);
      if (canvas.width !== w || canvas.height !== hgt) { canvas.width = w; canvas.height = hgt; }
      gl.viewport(0, 0, w, hgt);
      gl.uniform2f(uRes, w, hgt); gl.uniform1f(uTime, t); gl.uniform1f(uAmp, AMP);
      for (const r of regions) {
        const y0 = Math.max(0, Math.floor(r.top * s)), y1 = Math.min(hgt, Math.ceil((r.top + r.height) * s));
        if (y1 <= y0) continue;
        gl.scissor(0, hgt - y1, w, y1 - y0);
        gl.uniform1f(uMode, BG_MODES[r.mode] || 0);
        gl.uniform1f(uShift, r.top * s);
        r.rgb.forEach((c, i) => gl.uniform3fv(uC[i], c));
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
    },
  };
}
const hexRgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);

/* Pixel art: ordered-dither strokes, one per tool, seeded by your numbers. */
const BAYER = (() => {
  let m = [[0]];
  for (let k = 0; k < 3; k++) {
    const s = m.length, out = [];
    for (let y = 0; y < 2 * s; y++) {
      out.push([]);
      for (let x = 0; x < 2 * s; x++) out[y].push(4 * m[y % s][x % s] + [[0, 2], [3, 1]][y < s ? 0 : 1][x < s ? 0 : 1]);
    }
    m = out;
  }
  return m.map(row => row.map(v => (v + .5) / 64));
})();
const hashStr = s => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
const rng = seed => () => {
  seed = seed + 0x6D2B79F5 | 0;
  let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
  return ((t ^ t >>> 14) >>> 0) / 4294967296;
};
const HALO = ["#1f2bff", "#1f2bff", "#21c9e8", "#1f2bff", "#21c9e8", "#ff2fd0", "#1f2bff", "#33d35a"];

function pixelArt(canvas, W, H, ySpan = [.18, .82], grow = 1.5) {  // ySpan: vertical band stroke centers may use; grow: how far a small composition may be scaled up to fill the frame
  const rnd = rng(hashStr(`${D.label}|${tot.prompts}|${tot.sessions}|${D.tools.map(t => t.key).join()}|${W}x${H}`));
  const tools = D.tools.slice(0, 6), total = tools.reduce((a, t) => a + activity(t), 0) || 1;
  const unit = Math.min(W, H);
  // Every stroke is one of your tools, drawn from how you used it:
  //   thickness     how much you used it (its share of your activity)
  //   length        how long it stayed in your rotation (first day to last)
  //   left to right when in the period you used it (its average day)
  //   top to bottom what time of day (its average hour: 5 AM at the top, late nights at the bottom)
  //   tilt          up if you used it more as time went on, down if it faded
  //   curl          straight if you always used it at the same hours, curly if at all hours
  // The only randomness is a small wobble, seeded by your totals, so the same usage draws the same picture.
  const start = parseDay(D.range[0]).getTime(), span = Math.max(864e5, parseDay(D.range[1]).getTime() - start);
  const profile = t => {
    const days = [];
    let n = 0, sx = 0, first = 1, last = 0;
    for (const [day, by] of Object.entries(D.daily)) {
      const c = by[t.key];
      if (!c) continue;
      const x = Math.min(1, Math.max(0, (parseDay(day).getTime() - start) / span));
      days.push([x, c]); n += c; sx += c * x; first = Math.min(first, x); last = Math.max(last, x);
    }
    let early = 0, late = 0, hx = 0, hy = 0, hn = 0;
    for (const [x, c] of days) if (x < (first + last) / 2) early += c; else late += c;
    (D.hours[t.key] || []).forEach((c, h) => { const a = h / 12 * Math.PI; hx += c * Math.cos(a); hy += c * Math.sin(a); hn += c; });
    return {
      when: n ? sx / n : .5, stay: n ? last - first : .3,
      trend: n && last > first ? (late - early) / (late + early) : 0,
      hour: hn ? (Math.atan2(hy, hx) / Math.PI * 12 + 24) % 24 : 12,
      focus: hn ? Math.hypot(hx, hy) / hn : 0,  // 1 when every prompt came at the same hour
    };
  };
  const paths = tools.map(t => {
    const pf = profile(t), w = Math.sqrt(activity(t) / total);
    const len = unit * (.25 + .7 * w + .4 * pf.stay), th = unit * (.045 + .11 * w);
    const cx0 = W * (.15 + .7 * pf.when) + (rnd() - .5) * unit * .08;
    const cy0 = H * (ySpan[0] + (ySpan[1] - ySpan[0]) * ((pf.hour + 19) % 24) / 24) + (rnd() - .5) * unit * .08;
    const ang0 = -pf.trend * .8 + (rnd() - .5) * .5;
    const bend = (pf.hour < 12 ? 1 : -1) * (.06 + .34 * (1 - pf.focus)), pts = [];
    for (const dir of [1, -1]) {
      let x = cx0, y = cy0, ang = ang0 + (dir < 0 ? Math.PI : 0);
      for (let k = 0; k <= 8; k++) {
        pts.push([x, y, th * (1 - .45 * k / 8) * (dir < 0 ? .85 : 1)]);
        x += Math.cos(ang) * len / 16; y += Math.sin(ang) * len / 16; ang += bend * dir;
      }
    }
    return pts;
  });
  // Fit the whole composition (stroke thickness included) into the frame: center it, and shrink it if it's too big
  const all = paths.flat(), reach = 2.2;  // a stroke's dither and halo show out to about 2.2x its radius
  const minX = Math.min(...all.map(p => p[0] - p[2] * reach)), maxX = Math.max(...all.map(p => p[0] + p[2] * reach));
  const minY = Math.min(...all.map(p => p[1] - p[2] * reach)), maxY = Math.max(...all.map(p => p[1] + p[2] * reach));
  const box = [W * .05, H * Math.max(.07, ySpan[0] - .12), W * .95, H * Math.min(.95, ySpan[1] + .12)];  // clear of the header
  const k = Math.min(grow, (box[2] - box[0]) / (maxX - minX), (box[3] - box[1]) / (maxY - minY));
  const fx0 = (minX + maxX) / 2, fy0 = (minY + maxY) / 2, tx = (box[0] + box[2]) / 2, ty = (box[1] + box[3]) / 2;
  const strokes = tools.map((t, i) => {
    const pts = paths[i].map(([x, y, r]) => [tx + (x - fx0) * k, ty + (y - fy0) * k, r * k]);
    const body = new Float32Array(W * H), halo = new Float32Array(W * H);
    for (let cy = 0; cy < H; cy++) for (let cx = 0; cx < W; cx++) {
      let b = 0, hl = 0;
      for (const [px, py, r] of pts) {
        const d2 = (cx - px) ** 2 + (cy - py) ** 2, h2 = (cx - px - 2) ** 2 + (cy - py - 1.5) ** 2;
        b = Math.max(b, Math.exp(-d2 / (2 * r * r)));
        hl = Math.max(hl, Math.exp(-h2 / (2 * (r * 1.7) ** 2)));
      }
      body[cy * W + cx] = b; halo[cy * W + cx] = hl;
    }
    return { color: t.color, body, halo, core: i < 2, seed: i * 5 };
  });
  const sparkle = [.4, .55, .72][TIER];  // the more you used AI, the more the halos glitter
  function draw(p = 1, target = canvas) {
    const ctx = target.getContext("2d"), cs = target.width / W;
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, target.width, target.height);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = y * W + x, th = BAYER[y & 7][x & 7];
      let col = null;
      for (let k = strokes.length - 1; k >= 0; k--) {  // smallest first, so your top tool paints on top; halos only fill empty cells
        const s = strokes[k], f = s.body[i] * p, h = s.halo[i] * p;
        if (s.core && f * 1.5 - .62 > th) col = "#0d0c10";
        else if (f * 1.2 - .14 > th) col = s.color;
        else if (!col && s.halo[i] > .2 && s.body[i] < .5 && h * sparkle > th) col = HALO[(x * 7 + y * 13 + s.seed) % HALO.length];
      }
      if (col) { ctx.fillStyle = col; ctx.fillRect(Math.floor(x * cs), Math.floor(y * cs), Math.ceil(cs), Math.ceil(cs)); }
    }
  }
  return {
    draw,
    reveal(ms = 1600) {  // pixels build up from the dense cores outward
      if (reduce) return draw(1);
      const t0 = performance.now();
      const step = now => { const p = Math.min(1, (now - t0) / ms); draw(1 - Math.pow(1 - p, 3)); if (p < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    },
    png(scale = 10) {
      const big = document.createElement("canvas");
      big.width = W * scale; big.height = H * scale;
      draw(1, big);
      return big.toDataURL("image/png");
    },
  };
}

/* ---------- shared pieces ---------- */
const allActivity = D.tools.reduce((a, t) => a + activity(t), 0) || 1;
const svgIcon = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
const ICON = { close: svgIcon("M6 6l12 12M18 6L6 18") };
// Token rows: which models consumed your tokens, with anything a tool didn't attribute shown separately
const tokenRows = (limit = 5) => {
  const rows = D.model_tokens.slice(0, limit).map(m => ({ name: prettyModel(m.name), tool: m.tool, n: m.tokens, color: color(m.tool) }));
  if (D.unattributed_tokens > 0) rows.push({ name: "Model not recorded", tool: null, n: D.unattributed_tokens, color: "#b9b4a6" });
  return rows;
};
const tokHTML = (rows, anim, fmt = compact) => {
  const max = Math.max(1, ...rows.map(r => r.n));
  return `<div class="tok">${rows.map((r, i) => `<div class="tok-row ${anim ? "a" : ""}" style="--d:${(.25 + i * .06).toFixed(2)}s">
    <span class="nm">${esc(r.name)}${r.sub ? ` <em>${esc(r.sub)}</em>` : r.tool ? ` <em>${esc(toolName(r.tool))}</em>` : ""}</span><span class="v">${fmt(r.n)}</span>
    <i class="tok-bar"><b style="width:${Math.max(2, r.n / max * 100).toFixed(1)}%;background:${r.color}"></b></i></div>`).join("")}</div>`;
};

function calendarGrid() {  // 12 months x 31 days, each day colored by its top tool
  const end = parseDay(D.range[1]);
  const first = isYear ? new Date(+D.label, 0, 1) : new Date(end.getFullYear(), end.getMonth() - 11, 1);
  const max = Math.max(1, ...Object.values(D.daily).map(sum));
  let html = "";
  for (let m = 0; m < 12; m++) {
    const ms = new Date(first.getFullYear(), first.getMonth() + m, 1);
    const days = new Date(ms.getFullYear(), ms.getMonth() + 1, 0).getDate();
    html += `<span class="cal-m">${MONTHS[ms.getMonth()]}</span>`;
    for (let day = 1; day <= 31; day++) {
      const w = `--w:${m * 2 + day}`;  // a diagonal wave for the entrance
      if (day > days) { html += `<i class="none"></i>`; continue; }
      const k = dayKey(new Date(ms.getFullYear(), ms.getMonth(), day)), v = D.daily[k], n = sum(v);
      if (!n) { html += `<i style="${w}"></i>`; continue; }
      const topTool = Object.entries(v).sort((a, b) => b[1] - a[1])[0][0];
      html += `<i style="${w};background:${color(topTool)};--o:${(.45 + .55 * Math.sqrt(n / max)).toFixed(2)}" title="${niceDate(k)}: ${n}"></i>`;
    }
  }
  return `<div class="cal">${html}</div>`;
}

// The logo arc on the opening card: your most-used tool at the top, the rest alternating outward
function arcHTML() {
  const tools = D.tools.slice(0, 11), N = tools.length, mid = Math.floor((N - 1) / 2), R = 40;
  const span = N > 1 ? Math.min(200, 36 * (N - 1)) : 0;
  return tools.map((t, k) => {
    const slot = mid + Math.ceil(k / 2) * (k % 2 ? 1 : -1);
    const th = (90 + span / 2 - (N > 1 ? slot * span / (N - 1) : 0)) * Math.PI / 180;
    const x = 50 + R * Math.cos(th), y = R * Math.sin(th);
    return `<button class="arc-tile" data-tool="${t.key}" aria-label="${esc(t.name)} details"
      style="left:${x.toFixed(2)}cqw;top:calc(52cqh - ${y.toFixed(2)}cqw);--rot:${((th * 180 / Math.PI - 90) * -.4).toFixed(1)}deg">
      <span class="a" style="--d:${(.15 + k * .07).toFixed(2)}s">${sTile(t, "md")}</span></button>`;
  }).join("");
}

// What one hour of the day looked like: total and the tools behind it
const hourCaption = h => {
  const parts = D.tools.map(t => [t, D.hours[t.key][h]]).filter(x => x[1]).sort((a, b) => b[1] - a[1]);
  if (!sumHours[h]) return `<b>${hourLabel(h)}</b>: nothing at this hour.`;
  return `<b>${hourLabel(h)}</b>: ${full(sumHours[h])} prompts. ${parts.slice(0, 3).map(([t, n]) => `${esc(t.name)} ${full(n)}`).join(" · ")}`;
};

function timeSheetHTML() {  // your usage time in detail, opened from the hours card or the clock
  const rows = D.tools.filter(t => t.hours >= .1).sort((a, b) => b.hours - a.hours).map(t => ({ name: t.name, tool: null, n: t.hours, color: t.color }));
  const max24 = Math.max(1, ...sumHours), maxW = Math.max(1, ...sumWeek), ls = D.longest_session;
  const day = sumHours.map((v, h) => `<i title="${hourLabel(h)}: ${full(v)}" style="height:${Math.max(1, v / max24 * 100).toFixed(1)}%">${
    D.tools.map(t => D.hours[t.key][h] ? `<b style="flex:${D.hours[t.key][h]};background:${t.color}"></b>` : "").join("")}</i>`).join("");
  return `<div class="sheet-card" role="dialog" aria-modal="true" aria-label="Your time with AI">
    <button class="story-ic sheet-x" data-act="sheet-close" aria-label="Close">${ICON.close}</button>
    <div class="sheet-head"><div><p class="s-kick">Your time with AI</p><h2>${fmtFns.hours(tot.hours)} active hours</h2></div></div>
    <div class="sheet-stats">${[["Active days", full(tot.active_days)], ["Per active day", (tot.hours / Math.max(1, tot.active_days)).toFixed(1) + "h"],
      ["Peak hour", hourLabel(peakHour)], ["Busiest day", DAYS[peakDay].slice(0, 3)]].map(([l, v]) => `<div><b>${v}</b><span>${l}</span></div>`).join("")}</div>
    ${rows.length ? `<p class="s-kick sheet-sub">Hours by tool</p>${tokHTML(rows, false, n => fmtFns.hours(n) + "h")}` : ""}
    <p class="s-kick sheet-sub">Through the day</p>
    <div class="stack24">${day}</div>
    <div class="hlabels"><span>12a</span><span>6a</span><span>12p</span><span>6p</span><span>12a</span></div>
    <p class="s-kick sheet-sub">Through the week</p>
    <div class="week7">${sumWeek.map((v, i) => `<div><i class="${i === peakDay ? "pk" : ""}" style="height:${Math.max(2, v / maxW * 100).toFixed(1)}%" title="${DAYS[i]}: ${full(v)}"></i><span>${DAYS[i].slice(0, 2)}</span></div>`).join("")}</div>
    ${ls && ls.hours >= .5 ? `<dl class="sheet-facts"><div><dt>Longest session</dt><dd>${ls.hours.toFixed(1)} hours</dd></div>
      <div><dt>What</dt><dd>${esc(ls.title || ls.project || "Untitled")}</dd></div><div><dt>Where</dt><dd>${esc(toolName(ls.tool))}, ${niceDate(ls.date)}</dd></div></dl>` : ""}
  </div>`;
}

function sheetHTML(t) {  // a tool's details, opened from its logo
  const hrs = D.hours[t.key], ph = hrs.indexOf(Math.max(...hrs));
  const facts = [
    ["Go-to model", t.top_model && prettyModel(t.top_model)],
    ["Top project", t.top_project],
    ["Peak hour", Math.max(...hrs) ? hourLabel(ph) : null],
    ["Busiest day", t.busiest_day && `${niceDate(t.busiest_day[0])} (${t.busiest_day[1]})`],
    ["Go-to command", t.top_command],
    ["Lines written", t.lines ? full(t.lines) : null],
    ["Active", t.first && (t.first === t.last ? niceDate(t.first) : `${niceDate(t.first)} – ${niceDate(t.last)}`)],
  ].filter(f => f[1]);
  const stats = [[t.sessions_only ? "Sessions" : "Prompts", full(t.sessions_only ? t.sessions : t.prompts)],
    [t.sessions_only ? "Days" : "Sessions", full(t.sessions_only ? t.active_days : t.sessions)],
    ["Hours", fmtFns.hours(t.hours)], ["Tokens", t.tokens ? compact(t.tokens) : "–"]];
  const rows = t.model_tokens.map(([m, n]) => ({ name: prettyModel(m), tool: null, n, color: t.color }));
  return `<div class="sheet-card" role="dialog" aria-modal="true" aria-label="${esc(t.name)} details">
    <button class="story-ic sheet-x" data-act="sheet-close" aria-label="Close">${ICON.close}</button>
    <div class="sheet-head">${sTile(t, "md")}<div><p class="s-kick">${Math.round(activity(t) / allActivity * 100)}% of your activity</p><h2>${esc(t.name)}</h2></div></div>
    <div class="sheet-stats">${stats.map(([l, v]) => `<div><b>${v}</b><span>${l}</span></div>`).join("")}</div>
    <dl class="sheet-facts">${facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>
    ${rows.length ? `<p class="s-kick" style="margin:4cqw 0 2cqw">Tokens by model</p>${tokHTML(rows, false)}` : ""}
  </div>`;
}

/* Energy: what processing your tokens took in the data center. ai_recap.py does the estimate
   (per-token rates and their sources are documented there); this turns it into things you know. */
const EN = D.energy || { wh: 0, mix: {}, rates: {} };
const kWh = EN.wh / 1000;
const num1 = n => n >= 100 ? full(n) : n >= 10 ? n.toFixed(1).replace(/\.0$/, "") : n.toFixed(n >= 1 ? 1 : 2).replace(/\.?0+$/, "");
const energyParts = wh => wh >= 1e6 ? [wh / 1e6, "MWh"] : wh >= 1000 ? [wh / 1000, "kWh"] : [wh, "Wh"];
const many = n => n >= 10 ? full(n) : num1(n);
const energyStr = wh => { const [v, u] = energyParts(wh); return `${num1(v)} ${u}`; };
const energyRange = (lo, hi) => { const [a, ua] = energyParts(lo), [b, ub] = energyParts(hi); return ua === ub ? `${many(a)}–${many(b)} ${ub}` : `${many(a)} ${ua} – ${many(b)} ${ub}`; };
fmtFns.num1 = num1;
const EQUIV = {  // Wh for one of each
  phone: 15,     // a full smartphone charge, losses included
  ev: 170,       // a kilometer in an electric car
  kettle: 100,   // boiling a liter of water
  query: .3,     // a typical chatbot question (Epoch AI, Google and OpenAI all put it near 0.3 Wh)
};
const GPU_KW = 1, CO2_KG_PER_KWH = .47, WATER_L_PER_KWH = 1.1;  // a busy H100 with its server share; world grid (Ember); on-site cooling (Google)
const gpuHours = kWh / GPU_KW;
const asSpan = h => h >= 24 * 60 ? `${num1(h / 24 / 30.4)} months` : h >= 48 ? `${full(h / 24)} days` : `${num1(h)} hours`;
const kg = x => x >= 1000 ? `${many(x / 1000)} t` : x >= 1 ? `${many(x)} kg` : `${full(x * 1000)} g`;
const liters = x => x >= 1000 ? `${many(x / 1000)} m³` : `${many(x)} L`;
const MIX = [["output", "Generated", "#ff5fa2"], ["cache_write", "Cache writes", "#ffd84a"], ["input", "Fresh input", "#56c8f0"],
  ["cache_read", "Cache reads", "#8b5cf6"], ["unsplit", "Logged as one total", "#b9b4a6"]];

function energySheetHTML() {
  const r = EN.rates, mix = MIX.filter(([k]) => EN.mix[k]).map(([k, name, c]) => ({
    name, sub: `${compact(EN.mix[k])} × ${full(r[k])} Wh/M`, n: EN.mix[k] * r[k] / 1e6, color: c })).sort((a, b) => b.n - a.n);
  const byTool = D.tools.filter(t => t.wh >= 1).sort((a, b) => b.wh - a.wh).map(t => ({ name: t.name, sub: `${compact(t.tokens)} tokens`, n: t.wh, color: t.color }));
  const unsplit = D.tools.filter(t => t.unsplit_tokens >= t.tokens / 2 && t.tokens).map(t => t.name);
  return `<div class="sheet-card" role="dialog" aria-modal="true" aria-label="Your energy estimate">
    <button class="story-ic sheet-x" data-act="sheet-close" aria-label="Close">${ICON.close}</button>
    <div class="sheet-head"><div><p class="s-kick">Estimated from your tokens</p><h2>About ${energyStr(EN.wh)}</h2></div></div>
    <div class="sheet-stats">${[["GPU-hours", many(gpuHours)], ["CO₂", kg(kWh * CO2_KG_PER_KWH)], ["Cooling water", liters(kWh * WATER_L_PER_KWH)],
      ["Chatbot questions", compact(EN.wh / EQUIV.query)]].map(([l, v]) => `<div><b>${v}</b><span>${l}</span></div>`).join("")}</div>
    <p class="s-kick sheet-sub">By kind of token</p>${tokHTML(mix, false, energyStr)}
    ${byTool.length > 1 ? `<p class="s-kick sheet-sub">By tool</p>${tokHTML(byTool, false, energyStr)}` : ""}
    <p class="s-kick sheet-sub">How it's estimated</p>
    <div class="sheet-method">
      <p>Every kind of token gets a rate. Writing a token costs about 5× reading one, and re-reading a cached token about a tenth, the same ratios as API prices. Agents re-read your whole context on every step, so cache reads add up even though each one is cheap.</p>
      <p>The rates follow <a href="https://simonpcouch.com/blog/2026-01-20-cc-impact/" target="_blank" rel="noopener">Simon P. Couch's estimate for coding agents</a>, built on <a href="https://epoch.ai/gradient-updates/how-much-energy-does-chatgpt-use" target="_blank" rel="noopener">Epoch AI's</a> figures for long prompts. ${unsplit.length ? `${esc(unsplit.join(" and "))} ${unsplit.length > 1 ? "don't" : "doesn't"} log which tokens were cached, so ${unsplit.length > 1 ? "they get" : "it gets"} a typical agent mix of ${r.unsplit} Wh per million. ` : ""}With shorter contexts the rates are about half, so call it <b>${energyRange(EN.wh * .51, EN.wh)}</b>.</p>
      <p>GPU-hours assume a busy datacenter GPU draws about 1 kW with its share of the server. CO₂ uses the world-average grid, about 470 g per kWh (Ember). Water is on-site cooling, about 1.1 L per kWh (Google's Gemini figures). Training the models, your own computer and the network aren't counted.</p>
    </div>
    <p class="s-note">Labs don't publish per-token energy, so treat this as a ballpark.</p>
  </div>`;
}

/* The shareable summary card */
const summaryHTML = id => `<div class="sum" id="${id}">
  <div class="sum-art"><canvas width="${128 * 6}" height="${72 * 6}"></canvas></div>
  <div class="sum-cols">
    <div><p class="s-kick">Top tools</p><ol>${D.tools.slice(0, 5).map((t, i) => `<li><span>${i + 1}</span>${esc(t.name)}</li>`).join("")}</ol></div>
    <div><p class="s-kick">Top models</p><ol>${D.models.slice(0, 5).map((m, i) => `<li><span>${i + 1}</span>${esc(prettyModel(m.name))}</li>`).join("") || "<li>–</li>"}</ol></div>
  </div>
  <div class="sum-stats">
    <div><p class="s-kick">${tot.prompts ? "Prompts" : "Sessions"}</p><b>${compact(tot.prompts || tot.sessions)}</b></div>
    <div><p class="s-kick">Hours</p><b>${fmtFns.hours(tot.hours)}</b></div>
    <div><p class="s-kick">Tokens</p><b>${tot.tokens ? compact(tot.tokens) : "–"}</b></div>
  </div>
  <div class="sum-foot"><span>AI Recap</span><span>${esc(D.label)}</span></div>
</div>`;

/* ---------- the poster: a 1080x1920 image of your art and stats, drawn directly on a canvas ---------- */
async function poster() {
  if (document.fonts && document.fonts.ready) await document.fonts.ready;
  const W = 1080, H = 1920, M = 64, INK = "#0d0c10";
  const c = document.createElement("canvas"); c.width = W; c.height = H;
  const g = c.getContext("2d");
  const font = (w, px, mono) => `${w} ${px}px ${mono ? '"IBM Plex Mono", monospace' : '"Figtree", sans-serif'}`;
  const path = (x, y, w, h, r) => { g.beginPath(); if (g.roundRect) g.roundRect(x, y, w, h, r); else g.rect(x, y, w, h); };
  const panel = (x, y, w, h, fill = "#fff", r = 28, sh = 10) => {
    g.fillStyle = INK; path(x + sh, y + sh, w, h, r); g.fill();
    g.fillStyle = fill; path(x, y, w, h, r); g.fill();
    g.lineWidth = 6; g.strokeStyle = INK; path(x, y, w, h, r); g.stroke();
  };
  const fit = (s, max) => {
    if (g.measureText(s).width <= max) return s;
    while (s.length > 1 && g.measureText(s + "…").width > max) s = s.slice(0, -1);
    return s + "…";
  };
  const text = (s, x, y, f, fill = INK, align = "left", max = W) => { g.font = f; g.fillStyle = fill; g.textAlign = align; g.fillText(fit(String(s), max), x, y); };

  g.fillStyle = "#a7e5ee"; g.fillRect(0, 0, W, H);
  text(`AI RECAP · ${D.label.toUpperCase()}`, M, 96, font(600, 28, true));
  text(isYear ? `Your ${D.label} in AI` : `Your ${period} in AI`, M, 210, font(900, 100), INK, "left", W - 2 * M);
  g.font = font(800, 38);
  const tag = D.archetype.title, tw = g.measureText(tag).width + 44;
  g.fillStyle = INK; path(M, 240, tw, 62, 31); g.fill();
  text(tag, M + 22, 284, font(800, 38), "#fff");

  // the pixel art across the full width, drawn at a whole 8 px per art pixel so every square stays crisp
  let y = 336;
  const PX = 8, pad = 18, gw = Math.floor((W - 2 * M - 2 * pad) / PX), gh = 84;
  panel(M, y, W - 2 * M, gh * PX + 2 * pad);
  const art = document.createElement("canvas"); art.width = gw * PX; art.height = gh * PX;
  pixelArt(art, gw, gh, [.12, .88], 4).draw(1);
  g.imageSmoothingEnabled = false;
  g.drawImage(art, Math.round((W - art.width) / 2), y + pad);

  // the headline numbers, two by two
  y += gh * PX + 2 * pad + 36;
  const [ev, eu] = energyParts(EN.wh);
  const stats = [[tot.prompts ? "PROMPTS" : "SESSIONS", full(tot.prompts || tot.sessions)], ["ACTIVE HOURS", fmtFns.hours(tot.hours)],
    ["TOKENS", tot.tokens ? compact(tot.tokens) : "–"], ["ENERGY", EN.wh >= 1 ? num1(ev) : "–", EN.wh >= 1 ? eu : ""]];
  const gap = 24, sw = (W - 2 * M - gap) / 2, sh = 176;
  stats.forEach(([label, v, unit], i) => {
    const x = M + (i % 2) * (sw + gap), ty = y + Math.floor(i / 2) * (sh + gap);
    panel(x, ty, sw, sh, "#fff", 24, 8);
    text(label, x + 30, ty + 52, font(600, 24, true));
    g.font = font(900, 92); const vw = Math.min(g.measureText(v).width, sw - 60);
    text(v, x + 30, ty + 146, font(900, 92), INK, "left", sw - 60);
    if (unit) text(unit, x + 42 + vw, ty + 146, font(800, 40), INK, "left", Math.max(0, sw - 72 - vw));
  });
  y += 2 * sh + gap + 36;

  // the model that did the most: by tokens when tools report them, else by prompts answered
  const mt = D.model_tokens[0], mp = D.models[0];
  const top = tot.tokens && mt ? { name: mt.name, tool: mt.tool, n: mt.tokens, of: tot.tokens, what: "tokens" }
    : mp ? { name: mp.name, tool: mp.tool, n: mp.count, of: tot.prompts || 1, what: "prompts" } : null;
  if (top) {
    const pw = W - 2 * M, share = Math.min(1, top.n / Math.max(1, top.of));
    panel(M, y, pw, 262);
    text(top.what === "tokens" ? "TOP MODEL BY TOKENS" : "TOP MODEL", M + 34, y + 58, font(600, 26, true));
    g.fillStyle = color(top.tool); g.beginPath(); g.arc(M + 54, y + 120, 18, 0, Math.PI * 2); g.fill();
    g.lineWidth = 5; g.strokeStyle = INK; g.stroke();
    text(prettyModel(top.name), M + 90, y + 142, font(900, 64), INK, "left", pw - 124);
    text(`${toolName(top.tool)} · ${compact(top.n)} ${top.what} · ${Math.round(share * 100)}% of all`, M + 34, y + 196, font(500, 26, true), "rgba(13,12,16,.65)", "left", pw - 68);
    g.fillStyle = "rgba(13,12,16,.08)"; path(M + 34, y + 218, pw - 68, 16, 8); g.fill();
    g.fillStyle = color(top.tool); path(M + 34, y + 218, Math.max(16, (pw - 68) * share), 16, 8); g.fill();
    g.lineWidth = 3; g.strokeStyle = INK; path(M + 34, y + 218, pw - 68, 16, 8); g.stroke();
  }
  text("Made with AI Recap", W / 2, H - 56, font(500, 24, true), "rgba(13,12,16,.6)", "center");
  return c;
}

async function savePoster(btn) {
  const label = btn.textContent;
  btn.textContent = "Rendering…"; btn.disabled = true;
  try {
    const c = await poster();
    await new Promise(ok => c.toBlob(b => {
      const url = URL.createObjectURL(b);
      download(url, fileName("poster"));
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      ok();
    }, "image/png"));
    btn.textContent = label;
  } catch (err) {
    btn.textContent = "Couldn't render";
  }
  btn.disabled = false;
}

/* ---------- the cards ---------- */
function storyCards() {
  const cards = [], tools = D.tools, top = tools[0];
  const d = s => `style="--d:${s}s"`;

  cards.push({ fluid: TIERS[TIER][1], cls: "intro", html: () => `
    <div class="arc">${arcHTML()}</div>
    <div class="intro-copy">
      <p class="s-kick a">${isYear ? "Your year with AI" : "Your AI recap"}</p>
      <h1 class="s-title a" style="--d:.1s">AI Recap ${esc(D.label)}</h1>
      <p class="s-p a" ${d(.25)}><b>${plural(tools.length, "tool")}</b>, <b>${full(tot.prompts || tot.sessions)} ${tot.prompts ? "prompts" : "sessions"}</b> and <b>${plural(tot.active_days, "active day")}</b>${D.devices.length ? ` on ${D.devices.length} devices` : ""}.</p>
      <p class="s-hint a" ${d(.6)}>Tap a logo to open it<br>Scroll to start ↓</p>
    </div>` });

  if (tot.prompts) cards.push({ flat: "#ffe45c", art: "stack", artText: full(tot.prompts), cls: "stackcard", html: () => `
    <p class="s-tag a">${isYear ? `In ${esc(D.label)}` : `Over the ${esc(period)}`} you sent</p>
    <div class="s-box a" ${d(.35)}>
      <h2 class="s-h" style="margin:0"><span data-count="${tot.prompts}" data-fmt="full">${full(tot.prompts)}</span> prompts to your AI tools.</h2>
      <p class="s-p" style="margin-top:1.4cqh">About <b>${full(perDay)} a day</b> whenever you showed up, across <b>${plural(tot.sessions, "session")}</b>.</p>
    </div>` });

  if (tot.hours >= 1) cards.push({ fluid: HEAT, fx: "thermal", html: () => `
    <p class="s-kick a">Time spent pairing with AI</p>
    <button class="linkish s-big a" data-sheet="time" aria-label="See your time in detail" style="--fs:30cqw;--d:.1s"><span data-count="${tot.hours}" data-fmt="hours">${fmtFns.hours(tot.hours)}</span><small>hrs</small></button>
    <p class="s-p a" ${d(.25)}>That's <b>${(tot.hours / 8).toFixed(1).replace(/\.0$/, "")} full workdays</b> of back-and-forth. Only stretches where you or an agent were busy count.</p>
    ${D.longest_session && D.longest_session.hours >= .5 ? `<div class="s-box a" ${d(.4)}><p class="s-kick">Longest session</p>
      <p class="s-p"><b>${esc(D.longest_session.title || D.longest_session.project || "Untitled")}</b> in ${esc(toolName(D.longest_session.tool))}: ${D.longest_session.hours.toFixed(1)} hours on ${niceDate(D.longest_session.date)}.</p></div>` : ""}
    <button class="s-link a" data-sheet="time" style="--d:.5s">See your time in detail →</button>` });

  cards.push({ fluid: TIERS[TIER][1], html: () => `
    <p class="s-kick a">Your intensity</p>
    <h2 class="s-h a" style="margin-top:0;--d:.1s">You went <span class="hl">${TIERS[TIER][0]}</span>.</h2>
    <div class="tiers a" ${d(.25)}>${TIERS.map(([name, pal], i) => `<div class="tier ${i === TIER ? "me" : ""}" style="--g:${cssFluid(pal)}">${i === TIER ? "<em>You</em>" : ""}<span>${name}</span></div>`).join("")}</div>
    <p class="s-p a" ${d(.4)}><b>${full(perDay)}</b> ${tot.prompts ? "prompts" : "sessions"}${tot.hours ? ` and <b>${(tot.hours / Math.max(1, tot.active_days)).toFixed(1)}</b> active hours` : ""} on an average active day. The gradients in this recap move at your tier's pace.</p>
    <p class="s-note a" ${d(.5)}>Base: under 8 a day · Push: 8 to 20 · All-Out: 20+</p>` });

  if (tools.length > 1) cards.push({ flat: "#c9e4ff", mq: tools.map(t => t.name), html: () => `
    <p class="s-kick a">Your AI lineup</p>
    <h2 class="s-h a" style="margin-top:0;--d:.1s">${tools.length} tools in rotation.</h2>
    <ol class="rank">${tools.slice(0, 7).map((t, i) => `<li class="a" ${d(.2 + i * .06)}><button class="rank-btn" data-tool="${t.key}" aria-label="${esc(t.name)} details">
      <span class="n">${i + 1}</span>${sTile(t, "sm")}<span class="nm">${esc(t.name)}</span><span class="v">${Math.round(activity(t) / allActivity * 100)}%</span></button></li>`).join("")}</ol>
    <p class="s-note a" ${d(.6)}>Tap a tool for its details.</p>` });

  cards.push({ fluid: pixelPal(top.color), fx: "pixel", cls: "center", html: () => `
    <p class="s-kick a">Your #1 AI tool</p>
    <button class="tile-btn a" data-tool="${top.key}" aria-label="${esc(top.name)} details" ${d(.1)}>${sTile(top, "xl")}</button>
    <h2 class="s-h a" style="font-size:12cqw;--d:.2s">${esc(top.name)}</h2>
    <p class="s-p a" ${d(.3)}>${top.sessions_only ? `<b>${plural(top.sessions, "session")}</b>` : `<b>${full(top.prompts)}</b> prompts · <b>${full(top.sessions)}</b> sessions`}${top.hours >= 1 ? ` · <b>${fmtFns.hours(top.hours)}</b> hours` : ""}</p>
    ${top.top_model || top.top_project ? `<p class="s-p a" style="margin-top:1.2cqh;--d:.4s">${top.top_model ? `Mostly <b>${esc(prettyModel(top.top_model))}</b>` : ""}${top.top_model && top.top_project ? ", on " : top.top_project ? "Mostly on " : ""}${top.top_project ? `<b>${esc(top.top_project)}</b>` : ""}.</p>` : ""}` });

  cards.push({ flat: "#fff3d6", mq: `${tot.active_days} days`, html: () => `
    <p class="s-kick a">Your year, day by day</p>
    <h2 class="s-h a" style="margin-top:0;--d:.1s">You showed up on ${plural(tot.active_days, "day")}.</h2>
    <div class="s-box a" ${d(.25)}>${calendarGrid()}</div>
    <div class="s-legend a" ${d(.35)}>${tools.slice(0, 6).map(t => `<span><i style="background:${t.color}"></i>${esc(t.name)}</span>`).join("")}</div>
    ${D.busiest_day.date ? `<p class="s-p a" ${d(.45)}>Biggest day: <b>${longDate(D.busiest_day.date)}</b>, with <b>${full(D.busiest_day.count)}</b> ${tot.prompts ? "prompts" : "sessions"}.</p>` : ""}` });

  if (sum(sumHours)) {
    const max = Math.max(...sumHours), night = [22, 23, 0, 1, 2, 3].reduce((a, h) => a + sumHours[h], 0) / sum(sumHours);
    cards.push({ flat: "#ffe14d", mq: hourLabel(peakHour), html: () => `
      <p class="s-kick a">Your peak hour</p>
      <p class="s-big a" style="--fs:34cqw;--d:.1s">${peakHour % 12 || 12}<small>${peakHour < 12 ? "AM" : "PM"}</small></p>
      <div class="hbars a" ${d(.2)}>${sumHours.map((v, i) => `<button data-hour="${i}" class="${i === peakHour ? "pk sel" : ""}" style="height:${Math.max(3, v / max * 100)}%;--i:${i}" aria-label="${hourLabel(i)}: ${full(v)} prompts"></button>`).join("")}</div>
      <div class="hlabels a" ${d(.2)}><span>12a</span><span>6a</span><span>12p</span><span>6p</span><span>12a</span></div>
      <p class="s-note a hour-cap" ${d(.3)}>${hourCaption(peakHour)}</p>
      <p class="s-p a" ${d(.35)}>${night > .25 ? `<b>${Math.round(night * 100)}%</b> of your activity came after 10 PM.` : peakHour < 12 ? "You do your best work before lunch." : peakHour < 18 ? "Afternoons are when you hit your stride." : "Evenings are when things click."} <b>${DAYS[peakDay]}</b> was your busiest day of the week.</p>
      <button class="s-link a" data-sheet="time" style="--d:.45s">See your time in detail →</button>` });
  }

  if (D.streak.longest > 1) cards.push({ fluid: NIGHT, fx: "stars", dark: true, html: () => `
    <p class="s-kick a">Longest streak</p>
    <p class="s-big a" style="--fs:44cqw;--d:.1s"><span data-count="${D.streak.longest}" data-fmt="full">${D.streak.longest}</span></p>
    <h2 class="s-h a" ${d(.2)}>days in a row.</h2>
    <p class="s-p a" ${d(.35)}>${niceDate(D.streak.start)} to ${niceDate(D.streak.end)}, without missing a day.${D.streak.current > 1 ? ` You're on a <b>${D.streak.current}-day streak</b> right now.` : ""}</p>` });

  if (tot.tokens) cards.push({ fluid: PAL.sun, html: () => `
    <p class="s-kick a">Tokens processed</p>
    <p class="s-big a" style="--fs:24cqw;--d:.1s"><span data-count="${tot.tokens}" data-fmt="compact">${compact(tot.tokens)}</span></p>
    <p class="s-p a" style="margin-top:1.4cqh;--d:.2s">About <b>${compact(tot.tokens / 780000)}×</b> the length of <i>War and Peace</i>. Here's which models read it:</p>
    ${tokHTML(tokenRows(5), true)}
    ${tot.cost >= 1 ? `<p class="s-note a" ${d(.6)}>At API prices, Claude Code alone would have cost $${full(tot.cost)}.</p>` : ""}` });

  if (EN.wh >= 1) {
    const [v, unit] = energyParts(EN.wh);
    cards.push({ fluid: VOLT, fx: "volt", dark: true, cls: "energy", html: () => `
      <p class="s-kick a">The energy behind it</p>
      <p class="s-big a" style="--fs:${String(num1(v)).length > 4 ? 25 : 32}cqw;--d:.1s"><span data-count="${v}" data-fmt="num1">${num1(v)}</span><small>${unit}</small></p>
      <h2 class="s-h a" ${d(.2)}>of electricity, give or take.</h2>
      <p class="s-p a" ${d(.3)}>Your ${compact(tot.tokens)} tokens kept about <b>${many(gpuHours)} GPU-hours</b> of datacenter compute busy: one GPU flat out for ${asSpan(gpuHours)}.</p>
      <div class="s-grid three">
        <div class="s-box a" ${d(.4)}><b>${many(EN.wh / EQUIV.phone)}</b><span>phone charges</span></div>
        <div class="s-box a" ${d(.45)}><b>${many(EN.wh / EQUIV.ev)}</b><span>km in an electric car</span></div>
        <div class="s-box a" ${d(.5)}><b>${many(EN.wh / EQUIV.kettle)}</b><span>kettles boiled</span></div>
      </div>
      <button class="s-link a" data-sheet="energy" style="--d:.6s">How this is estimated →</button>` });
  }


  {
    const order = ["edit", "read", "shell", "search", "web", "mcp", "agents", "plan"];
    const acts = order.filter(k => tot.actions[k]).slice(0, tot.lines ? 5 : 6);
    if (acts.length || tot.lines) cards.push({ flat: "#c8f36a", mq: `${compact(sum(tot.actions))} actions`, html: () => `
      <p class="s-kick a">What your agents did</p>
      <h2 class="s-h a" style="margin-top:0;--d:.1s">${compact(sum(tot.actions))} actions, zero complaints.</h2>
      <div class="s-grid">
        ${tot.lines ? `<div class="s-box a" ${d(.2)}><b>${compact(tot.lines)}</b><span>Lines of code written</span></div>` : ""}
        ${acts.map((k, i) => `<div class="s-box a" ${d(.25 + i * .05)}><b>${compact(tot.actions[k])}</b><span>${esc(D.action_labels[k])}</span></div>`).join("")}
      </div>
      ${D.commands.length ? `<p class="s-p a" ${d(.55)}>Go-to command: <b class="mono">${esc(D.commands[0][0])}</b>, run ${full(D.commands[0][1])} times.</p>` : ""}` });
  }


  if (D.words.length > 5) {
    const words = D.words.slice(0, 20), max = words[0][1], min = words[words.length - 1][1], tk = D.talk;
    const shuffled = words.slice().sort((a, b) => a[0].localeCompare(b[0]));
    cards.push({ flat: "#ff7058", art: "squiggle", html: () => `
      <p class="s-kick a">In your own words</p>
      <h2 class="s-h a" style="margin-top:0;--d:.1s">You said “${esc(words[0][0])}” ${full(words[0][1])} times.</h2>
      <div class="s-cloud">${shuffled.map(([w, n], i) => { const t = (n - min) / Math.max(1, max - min); return `<span class="a" style="font-size:${(3.6 + t * 6.4).toFixed(1)}cqw;--o:${(.5 + t * .5).toFixed(2)};--d:${(.2 + i * .03).toFixed(2)}s">${esc(w)}</span>`; }).join("")}</div>
      <div class="s-grid three">
        ${tk.avg_chars ? `<div class="s-box a" ${d(.4)}><b>${full(tk.avg_chars)}</b><span>Characters in a typical prompt</span></div>` : ""}
        ${tk.please ? `<div class="s-box a" ${d(.45)}><b>${full(tk.please)}</b><span>Times you said please</span></div>` : ""}
        ${tk.continue ? `<div class="s-box a" ${d(.5)}><b>${full(tk.continue)}</b><span>Prompts that just said “continue”</span></div>` : ""}
      </div>` });
  }

  if (D.devices.length) cards.push({ flat: "#e3d8ff", mq: D.devices.map(dv => dv.name), html: () => `
    <p class="s-kick a">Across your devices</p>
    <h2 class="s-h a" style="margin-top:0;--d:.1s">${D.devices.length} computers, one recap.</h2>
    <ol class="rank">${D.devices.map((dv, i) => `<li class="a" ${d(.2 + i * .08)}><span class="n">${i + 1}</span><i></i><span class="nm">${esc(dv.name)}<em>${dv.tools.map(toolName).map(esc).join(", ")}</em></span><span class="v">${compact(dv.prompts)}</span></li>`).join("")}</ol>` });

  let art = null;
  cards.push({ flat: "#ffffff", cls: "paper", bleed: true, html: () => `
    <div class="px-cap a" ${d(.6)}>
      <p class="s-kick">Your year in pixels</p>
      <p class="s-p">Each stroke is one of your tools. Thicker means more use, left to right is when you used it, higher is earlier in the day, and it tilts up if your use grew. Nobody else gets this picture.</p>
      <div class="px-legend">${tools.slice(0, 6).map(t => `<span><i style="--c:${t.color}"></i>${esc(t.name)}</span>`).join("")}</div>
      <button class="story-btn sm" data-act="poster">Save art</button>
    </div>`,
    after: el => {  // the art fills the whole section, at the section's own shape
      const sec = el.closest(".slide"), cv = sec.querySelector(".px-full"), aspect = sec.clientWidth / sec.clientHeight;
      if (!art || Math.abs(aspect - art.aspect) > .03) {  // redraw at the new shape after a resize or rotation
        const H = aspect < 1 ? 128 : 90, W = Math.round(H * aspect);
        cv.width = W * 6; cv.height = H * 6;
        art = pixelArt(cv, W, H, [.14, .56]);
        art.aspect = aspect;
      }
      art.reveal();
    } });

  cards.push({ fluid: NIGHT_TEAL, fx: "stars", dark: true, cls: "center", html: () => `
    <p class="s-kick a">Your AI coding personality</p>
    <h1 class="s-title a" style="font-size:13cqw;--d:.1s">${esc(D.archetype.title)}</h1>
    <p class="s-p a" ${d(.3)}>${esc(D.archetype.blurb)}</p>
    ${D.archetype.traits.length ? `<div class="s-chips a" ${d(.45)}>${D.archetype.traits.map(t => `<span class="s-chip">also ${esc(t.replace(/^The /, "the "))}</span>`).join("")}</div>` : ""}` });

  cards.push({ flat: "#ff8a3d", art: "burst", cls: "sumcard", html: () => `
    <div class="a">${summaryHTML("storySummary")}</div>
    <div class="story-actions a" ${d(.3)}><button class="story-btn" data-act="poster" title="A 1080×1920 image with your art, prompts, hours, tokens, energy and top model">Save poster</button><button class="story-btn ghost" data-act="top">Back to top</button></div>`,
    after: el => { if (!el.dataset.drawn) { el.dataset.drawn = 1; pixelArt(el.querySelector(".sum-art canvas"), 128, 72).draw(1); } } });

  return cards;
}

/* ---------- backgrounds built from HTML and SVG ---------- */
// The number stack: your count repeated in colored bands sliding opposite ways (after Wrapped 2022)
const STACK_COLORS = ["#c8f562", "#ff8fb1", "#ff8a3d", "#a98bff", "#5fd3ff"];
const stackHTML = text => `<div class="bgart stack" aria-hidden="true">${STACK_COLORS.map((c, i) => {
  const run = `${esc(text)} `.repeat(6);
  return `<div class="stack-row" style="--c:${c};--i:${i}"><div class="stack-track"><span>${run}</span><span>${run}</span></div></div>`;
}).join("")}</div>`;

// Neon squiggles that draw themselves along the top and bottom of the card
function squiggleHTML() {
  const rnd = rng(hashStr(`squiggle|${D.label}|${tot.prompts}`));
  const curve = pts => pts.reduce((d, p, i) => {
    if (!i) return `M${p[0]} ${p[1]}`;
    const p0 = pts[i - 2] || pts[i - 1], p1 = pts[i - 1], p3 = pts[i + 1] || p;
    const c = v => v.toFixed(1);
    return `${d} C${c(p1[0] + (p[0] - p0[0]) / 6)} ${c(p1[1] + (p[1] - p0[1]) / 6)} ${c(p[0] - (p3[0] - p1[0]) / 6)} ${c(p[1] - (p3[1] - p1[1]) / 6)} ${c(p[0])} ${c(p[1])}`;
  }, "");
  const lines = ["#c8f562", "#5fd3ff", "#ffe45c", "#ff8fb1"].map((c, k) => {
    const [lo, hi] = k < 2 ? [40, 230] : [770, 960], pts = [];
    for (let x = -100; x <= 1700; x += 180) pts.push([x, lo + rnd() * (hi - lo)]);
    const d = curve(pts);
    return `<g style="--k:${k};--c:${c}"><path class="sq-o" d="${d}" pathLength="1"/><path class="sq-c" d="${d}" pathLength="1"/></g>`;
  });
  return `<div class="bgart squiggles" aria-hidden="true"><svg viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">${lines.join("")}</svg></div>`;
}

// Spiky starbursts poking in from the top and bottom edges, each turning at its own pace (after Wrapped 2022)
const starPath = (n, R, r, rot = 0) => Array.from({ length: n * 2 }, (_, i) => {
  const a = rot + i * Math.PI / n, rad = i % 2 ? r : R;
  return `${i ? "L" : "M"}${(Math.cos(a) * rad).toFixed(1)} ${(Math.sin(a) * rad).toFixed(1)}`;
}).join("") + "Z";
// [edge, x %, size vh, spikes, color, inner radius, seconds per turn]; black stays clear of the corner labels and the buttons
const BURSTS = [
  ["top", 12, 60, 14, "#ffd84a", 62, 90], ["top", 36, 46, 11, "#0d0c10", 58, -70], ["top", 63, 70, 16, "#8b5cf6", 66, 100], ["top", 89, 54, 12, "#ffd84a", 60, -80],
  ["bottom", 9, 56, 12, "#0d0c10", 60, -85], ["bottom", 37, 72, 15, "#8b5cf6", 64, 95], ["bottom", 66, 50, 11, "#ffd84a", 58, -75], ["bottom", 91, 64, 14, "#0d0c10", 62, 90],
];
const burstHTML = () => `<div class="bgart bursts" aria-hidden="true">${BURSTS.map(([edge, x, size, n, fill, inner, secs]) =>
  `<svg class="burst" viewBox="-100 -100 200 200" style="left:${x}%;width:${size}vh;${edge}:${(-size * .6).toFixed(1)}vh">
    <g style="animation-duration:${Math.abs(secs)}s;animation-direction:${secs < 0 ? "reverse" : "normal"}"><path d="${starPath(n, 100, inner)}" fill="${fill}"/></g></svg>`).join("")}</div>`;
const artHTML = c => c.art === "stack" ? stackHTML(c.artText) : c.art === "squiggle" ? squiggleHTML() : burstHTML();

/* ---------- the page: every card is a full-screen section you scroll through ---------- */
// Giant outlined words that drift past in the side areas of wide screens on flat cards (hidden behind the column);
// fluid cards keep their gradient clean
const decoHTML = words => {
  const run = esc([].concat(words).join(" ✦ ") + " ✦ ").repeat(4);
  return `<div class="deco" aria-hidden="true">${[0, 1, 2].map(k => `<div class="mq mq-${k}"><div class="mq-track"><span>${run}</span><span>${run}</span></div></div>`).join("")}</div>`;
};
const Story = (() => {
  const cards = storyCards();
  const root = document.createElement("main");
  root.className = "story";
  root.setAttribute("aria-label", `AI Recap ${D.label}`);
  // The fixed WebGL canvas sits behind everything and draws each "fluid" section's background in its
  // own strip; flat sections paint their own color (and any HTML background) over it. Each section's
  // column is the size container for its cq units.
  root.innerHTML = `
    <canvas class="story-bg" aria-hidden="true"></canvas>
    <div class="story-scroll" tabindex="-1">${cards.map((c, i) => `
      <section class="slide ${c.flat ? "flat" : "fluid"} ${c.dark ? "dark" : ""}" data-i="${i}" aria-label="Card ${i + 1} of ${cards.length}"
        style="${c.flat ? `--flat:${c.flat}` : `--fluidcss:${cssFluid(c.fluid)}`}">
        ${c.bleed ? `<canvas class="px-full" role="img" aria-label="Pixel art made from your year"></canvas>` : c.art ? artHTML(c) : c.mq && c.flat ? decoHTML(c.mq) : ""}
        <div class="story-frame"><div class="scard ${c.cls || ""}">${c.html()}</div></div>
      </section>`).join("")}</div>
    <nav class="story-bars" aria-label="Cards">${cards.map((_, i) => `<button data-go="${i}" aria-label="Go to card ${i + 1}"><b></b></button>`).join("")}</nav>
    <div class="story-top"><span>AI Recap · ${esc(D.label)}</span><span class="story-count" aria-hidden="true"></span></div>
    <div class="sheet" hidden><div class="sheet-box"></div></div>
    <p class="story-hint">Scroll or use ↑ ↓ · tap logos, hours and bars for details</p>`;
  document.body.appendChild(root);
  const scroller = root.querySelector(".story-scroll"), secs = [...scroller.children];
  const bars = root.querySelector(".story-bars"), counter = root.querySelector(".story-count"), bg = root.querySelector(".story-bg");
  const sheet = root.querySelector(".sheet"), sheetBox = root.querySelector(".sheet-box");
  const fl = fluid(bg, .35);
  if (!fl) root.classList.add("nofx");
  const shaderBg = cards.map(c => c.fluid ? { mode: c.fx || "liquid", rgb: c.fluid.map(hexRgb) } : null);
  let idx = -1, target = 0, sheetFor = null, last = 0;

  const live = new Set();
  function enter(i) {  // a card starts arriving: play its entrance (again, if it's been away)
    if (live.has(i)) return;
    live.add(i);
    const el = secs[i].querySelector(".scard");
    el.classList.add("on");
    el.querySelectorAll("[data-count]").forEach(countUp);
    cards[i].after?.(el);
  }
  function leave(i) {  // fully off screen: reset so the entrance replays next time
    if (!live.delete(i)) return;
    secs[i].querySelector(".scard").classList.remove("on");
  }
  function setCurrent(i) {
    if (i === idx) return;
    idx = i;
    const c = cards[i];
    root.classList.toggle("on-dark", !!c.dark);
    document.querySelector('meta[name="theme-color"]').content = c.flat || c.fluid[0];
    [...bars.children].forEach((b, j) => b.classList.toggle("done", j <= i));
    counter.textContent = `${String(i + 1).padStart(2, "0")} / ${cards.length}`;
    history.replaceState(null, "", i ? `#${i}` : location.pathname + location.search);
  }
  // Glide to a card with an eased animation. `target` runs ahead of what's on screen, so quick
  // presses chain (down, down, down = three cards). Native snapping is off while a glide runs.
  let glideRaf = 0;
  const ease = p => p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
  function go(i) {
    target = Math.max(0, Math.min(cards.length - 1, i));
    const from = scroller.scrollTop, to = secs[target].offsetTop;
    cancelAnimationFrame(glideRaf);
    if (reduce || Math.abs(to - from) < 2) { scroller.scrollTop = to; glideRaf = 0; scroller.style.scrollSnapType = ""; return; }
    scroller.style.scrollSnapType = "none";
    const t0 = performance.now(), dur = Math.min(1000, 520 + Math.abs(to - from) / innerHeight * 90);
    const step = now => {
      const p = Math.min(1, (now - t0) / dur);
      scroller.scrollTop = from + (to - from) * ease(p);
      if (p < 1) glideRaf = requestAnimationFrame(step);
      else { glideRaf = 0; scroller.style.scrollSnapType = ""; }
    };
    glideRaf = requestAnimationFrame(step);
  }
  const step = d => go((glideRaf ? target : idx) + d);

  // Wheel and trackpad: one gesture moves one card. A trackpad flick keeps sending smaller and
  // smaller "momentum" events; those are ignored, while a pause or a fresh, harder push counts again.
  let wheelAcc = 0, wheelAt = 0, wheelLast = 0, wheelSpent = false;
  scroller.addEventListener("wheel", e => {
    if (e.ctrlKey || sheetFor) return;  // pinch-zoom, or a sheet is open
    e.preventDefault();
    const now = performance.now(), dy = e.deltaMode === 1 ? e.deltaY * 40 : e.deltaY, mag = Math.abs(dy);
    const fresh = now - wheelAt > 180 || (mag >= 50 && mag > wheelLast * 1.3);
    wheelAt = now; wheelLast = mag;
    if (fresh) { wheelSpent = false; wheelAcc = 0; }
    if (wheelSpent) return;
    wheelAcc += dy;
    if (Math.abs(wheelAcc) >= 30) { wheelSpent = true; step(Math.sign(wheelAcc)); }
  }, { passive: false });

  const fluidOnScreen = new Set();  // the gradient only animates while a fluid section is on screen
  const io = new IntersectionObserver(entries => entries.forEach(e => {
    const i = +e.target.dataset.i, s = e.target;
    s.classList.toggle("near", e.isIntersecting);
    if (s.classList.contains("fluid")) e.isIntersecting ? fluidOnScreen.add(s) : fluidOnScreen.delete(s);
    if (e.intersectionRatio >= .15) enter(i);
    if (e.intersectionRatio >= .55) {
      setCurrent(i);
      if (!glideRaf) target = i;  // keep in step with touch and scrollbar scrolling
    }
    if (!e.isIntersecting) leave(i);
  }), { root: scroller, threshold: [0, .15, .55] });
  secs.forEach(s => io.observe(s));

  // While scrolling, the leaving card shrinks, fades and drifts off as the next one rises in;
  // the decor behind moves slower than the content for depth.
  const frames = secs.map(s => s.querySelector(".story-frame")), decor = secs.map(s => s.querySelector(".deco, .px-full, .bgart"));
  let motionRaf = 0;
  function motion() {
    motionRaf = 0;
    const h = scroller.clientHeight, top = scroller.scrollTop;
    secs.forEach((s, i) => {
      const p = (s.offsetTop - top) / h, a = Math.abs(p);
      if (a > 1.05) return;
      const still = a < .002;
      frames[i].style.transform = still ? "" : `translateY(${(p * 16).toFixed(2)}vh) scale(${(1 - a * .07).toFixed(3)})`;
      frames[i].style.opacity = still ? "" : Math.max(0, 1 - a * 1.2).toFixed(3);
      if (decor[i]) decor[i].style.transform = still ? "" : `translateY(${(p * -9).toFixed(2)}vh)`;
    });
  }
  // Each fluid section on screen gets its own strip of the canvas, at its current position.
  function paint(now) {
    if (!fl) return;
    fl.draw(now / 1000, [...fluidOnScreen].map(s => {
      const r = s.getBoundingClientRect();
      return { ...shaderBg[+s.dataset.i], top: r.top, height: r.height };
    }));
  }
  scroller.addEventListener("scroll", () => {
    if (reduce) return paint(0);  // still backgrounds, but they follow the scroll
    if (!motionRaf) motionRaf = requestAnimationFrame(motion);
  }, { passive: true });

  function loop(now) {
    if (fl && !reduce && fluidOnScreen.size && !document.hidden) paint(now);
    requestAnimationFrame(loop);
  }

  // The prompts card's "In 2026 you sent" tag trails your cursor around the card, tilting as it
  // swings, and floats back home when you leave the card or scroll. Mouse only.
  const tag = root.querySelector(".stackcard .s-tag");
  if (tag && !reduce) {
    let x = 0, y = 0, tx = 0, ty = 0, rot = 0, raf = 0;
    const tick = () => {
      const px = x;
      x += (tx - x) * .14; y += (ty - y) * .14;
      rot += (Math.max(-14, Math.min(14, (x - px) * .5)) - rot) * .18;
      const done = Math.abs(tx - x) + Math.abs(ty - y) < .3 && Math.abs(rot) < .05;
      if (done) { x = tx; y = ty; rot = 0; }
      tag.style.translate = x || y ? `${x.toFixed(1)}px ${y.toFixed(1)}px` : "";
      tag.style.rotate = rot ? `${rot.toFixed(2)}deg` : "";
      raf = done ? 0 : requestAnimationFrame(tick);
    };
    const kick = () => { if (!raf) raf = requestAnimationFrame(tick); };
    const home = () => { if (tx || ty) { tx = ty = 0; kick(); } };
    tag.closest(".slide").addEventListener("pointermove", e => {
      if (e.pointerType !== "mouse" || sheetFor) return;
      const r = tag.getBoundingClientRect(), w = tag.offsetWidth, h = tag.offsetHeight;
      const hx = r.left + r.width / 2 - x, hy = r.top + r.height / 2 - y;  // its center at rest
      const cx = Math.min(innerWidth - w / 2 - 12, Math.max(w / 2 + 12, e.clientX + 18 + w / 2));
      const cy = Math.min(innerHeight - h / 2 - 12, Math.max(h / 2 + 12, e.clientY + 22 + h / 2));
      tx = cx - hx; ty = cy - hy;
      kick();
    });
    tag.closest(".slide").addEventListener("pointerleave", home);
    scroller.addEventListener("scroll", home, { passive: true });
  }

  const SHEETS = { time: timeSheetHTML, energy: energySheetHTML };
  function openSheet(key) {
    if (!SHEETS[key] && !T[key]) return;
    sheetFor = key;
    sheetBox.innerHTML = SHEETS[key] ? SHEETS[key]() : sheetHTML(T[key]);
    sheet.hidden = false;
    sheet.querySelector(".sheet-x").focus({ preventScroll: true });
  }
  function closeSheet() {
    if (!sheetFor) return;
    sheetFor = null;
    sheet.hidden = true; sheetBox.innerHTML = "";
    scroller.focus({ preventScroll: true });
  }

  root.addEventListener("click", e => {
    if (e.target === sheet || e.target === sheetBox) return closeSheet();  // tap outside the sheet's card
    const opener = e.target.closest("[data-tool], [data-sheet]");
    if (opener) return openSheet(opener.dataset.tool || opener.dataset.sheet);
    const hour = e.target.closest("[data-hour]");
    if (hour) {  // show that hour's breakdown
      const card = hour.closest(".scard");
      card.querySelectorAll("[data-hour]").forEach(b => b.classList.toggle("sel", b === hour));
      card.querySelector(".hour-cap").innerHTML = hourCaption(+hour.dataset.hour);
      return;
    }
    const jump = e.target.closest("[data-go]");
    if (jump) return go(+jump.dataset.go);
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const act = btn.dataset.act;
    if (act === "sheet-close") closeSheet();
    if (act === "top") go(0);
    if (act === "poster") savePoster(btn);
  });

  addEventListener("keydown", e => {
    if (sheetFor) {
      if (e.key === "Escape") { e.preventDefault(); closeSheet(); }
      return;
    }
    if (e.target.closest?.("button") && (e.key === " " || e.key === "Enter")) return;
    const d = { ArrowDown: 1, PageDown: 1, ArrowRight: 1, " ": e.shiftKey ? -1 : 1, ArrowUp: -1, PageUp: -1, ArrowLeft: -1 }[e.key];
    if (d) step(d);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(cards.length - 1);
    else return;
    e.preventDefault();
  });

  const startAt = location.hash.match(/^#(?:story-)?(\d+)$/), first = startAt ? Math.min(+startAt[1], cards.length - 1) : 0;
  if (first) scroller.scrollTop = secs[first].offsetTop;
  if (reduce) requestAnimationFrame(() => paint(0));
  target = first;
  setCurrent(first);
  scroller.focus({ preventScroll: true });
  requestAnimationFrame(loop);
  return { go, openSheet };
})();
