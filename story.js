/* ---------- story mode: tap-through 9:16 cards ---------- */
// Three kinds of card: flat pastel cards carry the big type, fluid gradient cards
// get wilder with your usage tier (Base, Push, All-Out), and one card turns your
// year into dithered pixel art that is unique to your numbers.

const mixHex = (a, b, k) => {
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const x = rgb(a), y = rgb(b);
  return "#" + x.map((v, i) => Math.round(v + (y[i] - v) * k).toString(16).padStart(2, "0")).join("");
};
const PAL = {
  base:   ["#f4f0dc", "#56c8f0", "#dff36e", "#bfe9ff"],
  push:   ["#3fc3f3", "#ff86a0", "#b7a6ff", "#f4f0dc"],
  allout: ["#c8f562", "#ff6a1a", "#ff6f96", "#ffd84a"],
  candy:  ["#ffc4d6", "#b59cff", "#69d4ff", "#fff2c7"],
  sun:    ["#ffe45c", "#ff8a3d", "#fff3d6", "#ff7aa8"],
};
const toolPal = c => ["#f4f0dc", mixHex(c, "#ffffff", .5), c, mixHex(c, "#ffffff", .2)];
const activity = t => t.sessions_only ? t.sessions : t.prompts;
const TIERS = [["Base", PAL.base, .25], ["Push", PAL.push, .6], ["All-Out", PAL.allout, 1]];
const perDay = (tot.prompts || tot.sessions) / Math.max(1, tot.active_days);
const TIER = perDay >= 20 ? 2 : perDay >= 8 ? 1 : 0;
const AMP = TIERS[TIER][2];
const cssFluid = p => `radial-gradient(55% 45% at 25% 20%, ${p[1]}, transparent 70%), radial-gradient(60% 55% at 80% 62%, ${p[2]}, transparent 72%), radial-gradient(50% 40% at 30% 96%, ${p[3]}, transparent 70%), ${p[0]}`;
const sTile = (t, cls = "") => `<span class="s-tile ${cls}" style="--c:${t.color};--c1:${mixHex(t.color, "#ffffff", .45)};--c2:${mixHex(t.color, "#000000", .35)};--fg:${isLight(t.color) ? "#16131c" : "#fff"}">${logo(t)}</span>`;
const fitBig = s => `--fs:${Math.min(32, 150 / String(s).length).toFixed(1)}cqw`;

/* Fluid gradient: domain-warped noise, after "Base / Push / All-Out" intensity cards. */
function fluid(canvas, res = .5) {  // res: render scale; smooth gradients don't need full resolution
  const gl = canvas.getContext("webgl", { antialias: false, depth: false, alpha: false });
  if (!gl) return null;
  const vs = "attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }";
  const fs = `
    #ifdef GL_FRAGMENT_PRECISION_HIGH
    precision highp float;
    #else
    precision mediump float;
    #endif
    uniform vec2 uRes; uniform float uTime, uAmp; uniform vec3 uC0, uC1, uC2, uC3;
    float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float n(vec2 p) { vec2 i = floor(p), f = fract(p), u = f * f * (3. - 2. * f);
      return mix(mix(h(i), h(i + vec2(1., 0.)), u.x), mix(h(i + vec2(0., 1.)), h(i + vec2(1., 1.)), u.x), u.y); }
    float fbm(vec2 p) { float v = 0., a = .5; for (int i = 0; i < 5; i++) { v += a * n(p); p = p * 2.02 + 17.3; a *= .5; } return v; }
    void main() {
      vec2 uv = gl_FragCoord.xy / uRes.y * 1.6;
      float t = uTime * (.03 + .05 * uAmp), w = 1.5 + 3. * uAmp, e = .18 - .1 * uAmp;
      vec2 q = vec2(fbm(uv + t), fbm(uv + vec2(5.2, 1.3) - t));
      vec2 r = vec2(fbm(uv + w * q + vec2(1.7, 9.2) + t * 1.4), fbm(uv + w * q + vec2(8.3, 2.8) - t * 1.1));
      float f = fbm(uv + w * r);
      vec3 col = uC0;
      col = mix(col, uC1, smoothstep(.35 - e, .35 + e, f));
      col = mix(col, uC2, smoothstep(.55 - e, .55 + e, f + .3 * (r.y - .5)));
      col = mix(col, uC3, smoothstep(.72 - e, .72 + e, f * (.6 + q.x)));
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
  const uRes = U("uRes"), uTime = U("uTime"), uAmp = U("uAmp"), uC = [0, 1, 2, 3].map(i => U("uC" + i));
  const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);
  let cur = null, tgt = null, amp = AMP, ampT = AMP;
  return {
    set(pal, a) { tgt = pal.map(rgb); ampT = a; if (!cur) cur = tgt.map(c => c.slice()); },
    frame(t, dt) {  // colors and intensity ease toward the current card's
      if (!cur) return;  // nothing to draw until a fluid card sets colors
      const k = 1 - Math.exp(-dt / 260);
      cur.forEach((c, i) => c.forEach((v, j) => { c[j] = v + (tgt[i][j] - v) * k; }));
      amp += (ampT - amp) * k;
      const s = Math.min(devicePixelRatio || 1, 2) * res;
      const w = Math.round(canvas.clientWidth * s), hgt = Math.round(canvas.clientHeight * s);
      if (canvas.width !== w || canvas.height !== hgt) { canvas.width = w; canvas.height = hgt; }
      gl.viewport(0, 0, w, hgt);
      gl.uniform2f(uRes, w, hgt); gl.uniform1f(uTime, t); gl.uniform1f(uAmp, amp);
      cur.forEach((c, i) => gl.uniform3fv(uC[i], c));
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
  };
}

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

function pixelArt(canvas, W, H, ySpan = [.18, .82]) {  // ySpan: vertical band stroke centers may use
  const rnd = rng(hashStr(`${D.label}|${tot.prompts}|${tot.sessions}|${D.tools.map(t => t.key).join()}|${W}x${H}`));
  const tools = D.tools.slice(0, 6), total = tools.reduce((a, t) => a + activity(t), 0) || 1;
  const unit = Math.min(W, H);
  const paths = tools.map(t => {
    const w = Math.sqrt(activity(t) / total);
    const len = unit * (.35 + .9 * w), th = unit * (.045 + .11 * w);
    // Grow the stroke out from a center point that sits inside the canvas, so big strokes stay visible
    const cx0 = W * (.22 + .56 * rnd()), cy0 = H * (ySpan[0] + (ySpan[1] - ySpan[0]) * rnd()), ang0 = rnd() * Math.PI * 2;
    const bend = (rnd() - .5) * .36, pts = [];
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
  const box = [W * .05, H * Math.max(.03, ySpan[0] - .12), W * .95, H * Math.min(.97, ySpan[1] + .12)];
  const k = Math.min(1.5, (box[2] - box[0]) / (maxX - minX), (box[3] - box[1]) / (maxY - minY));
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
        else if (!col && s.halo[i] > .2 && s.body[i] < .5 && h * .55 > th) col = HALO[(x * 7 + y * 13 + s.seed) % HALO.length];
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

/* The shareable summary card, used as the story's last card and the page's last section. */
const summaryHTML = id => `<div class="sum" id="${id}">
  <div class="sum-art"><canvas width="${128 * 6}" height="${72 * 6}"></canvas></div>
  <div class="sum-cols">
    <div><p class="s-kick">Top tools</p><ol>${D.tools.slice(0, 5).map((t, i) => `<li><span>${i + 1}</span>${esc(t.name)}</li>`).join("")}</ol></div>
    <div><p class="s-kick">Top models</p><ol>${D.models.slice(0, 5).map((m, i) => `<li><span>${i + 1}</span>${esc(prettyModel(m.name))}</li>`).join("") || "<li>–</li>"}</ol></div>
  </div>
  <div class="sum-stats">
    <div><p class="s-kick">${tot.prompts ? "Prompts" : "Sessions"}</p><b>${compact(tot.prompts || tot.sessions)}</b></div>
    <div><p class="s-kick">Active hours</p><b>${fmtFns.hours(tot.hours)}</b></div>
  </div>
  <div class="sum-foot"><span>AI Recap</span><span>${esc(D.label)}</span></div>
</div>`;

/* ---------- the cards ---------- */
function storyCards() {
  const cards = [], tools = D.tools, top = tools[0];
  const all = tools.reduce((a, t) => a + activity(t), 0) || 1;
  const d = s => `style="--d:${s}s"`;

  cards.push({ flat: "#a7e5ee", cls: "center", dur: 5000, html: () => `
    <h1 class="s-title a">AI</h1><h1 class="s-title a" ${d(.1)}>Recap</h1><h1 class="s-title a" ${d(.2)}>${esc(D.label)}</h1>
    <div class="s-logos a" ${d(.45)}>${tools.map(t => sTile(t)).join("")}</div>
    <p class="s-hint a" ${d(.75)}>Tap to start</p>` });

  if (tot.prompts) cards.push({ fluid: PAL.base, html: () => `
    <p class="s-kick a">${isYear ? `In ${esc(D.label)}` : `Over the ${esc(period)}`} you sent</p>
    <p class="s-big a" style="${fitBig(full(tot.prompts))};--d:.1s"><span data-count="${tot.prompts}" data-fmt="full">${full(tot.prompts)}</span></p>
    <h2 class="s-h a" ${d(.2)}>prompts to your AI tools.</h2>
    <p class="s-p a" ${d(.35)}>About <b>${full(perDay)} a day</b> whenever you showed up, across <b>${plural(tot.sessions, "session")}</b>.</p>` });

  cards.push({ fluid: TIERS[TIER][1], html: () => `
    <p class="s-kick a">Your intensity</p>
    <h2 class="s-h a" style="margin-top:0;--d:.1s">You went <span class="hl">${TIERS[TIER][0]}</span>.</h2>
    <div class="tiers a" ${d(.25)}>${TIERS.map(([name, pal], i) => `<div class="tier ${i === TIER ? "me" : ""}" style="--g:${cssFluid(pal)}">${i === TIER ? "<em>You</em>" : ""}<span>${name}</span></div>`).join("")}</div>
    <p class="s-p a" ${d(.4)}><b>${full(perDay)}</b> ${tot.prompts ? "prompts" : "sessions"}${tot.hours ? ` and <b>${(tot.hours / Math.max(1, tot.active_days)).toFixed(1)}</b> active hours` : ""} on an average active day. The backgrounds in this story move at your tier's speed.</p>
    <p class="s-note a" ${d(.5)}>Base: under 8 a day · Push: 8 to 20 · All-Out: 20+</p>` });

  if (tools.length > 1) cards.push({ flat: "#d8cbff", dur: 8000, html: () => `
    <p class="s-kick a">Your AI lineup</p>
    <h2 class="s-h a" style="margin-top:0;--d:.1s">${tools.length} tools in rotation.</h2>
    <ol class="rank">${tools.slice(0, 6).map((t, i) => `<li class="a" ${d(.2 + i * .07)}><span class="n">${i + 1}</span>${sTile(t, "sm")}<span class="nm">${esc(t.name)}</span><span class="v">${Math.round(activity(t) / all * 100)}%</span></li>`).join("")}</ol>` });

  cards.push({ fluid: toolPal(top.color), cls: "center", html: () => `
    <p class="s-kick a">Your #1 AI tool</p>
    <div class="a" ${d(.1)}>${sTile(top, "xl")}</div>
    <h2 class="s-h a" style="font-size:12cqw;--d:.2s">${esc(top.name)}</h2>
    <p class="s-p a" ${d(.3)}>${top.sessions_only ? `<b>${plural(top.sessions, "session")}</b>` : `<b>${full(top.prompts)}</b> prompts · <b>${full(top.sessions)}</b> sessions`}${top.hours >= 1 ? ` · <b>${fmtFns.hours(top.hours)}</b> hours` : ""}</p>
    ${top.top_model || top.top_project ? `<p class="s-p a" style="margin-top:1.2cqh;--d:.4s">${top.top_model ? `Mostly <b>${esc(prettyModel(top.top_model))}</b>` : ""}${top.top_model && top.top_project ? ", on " : top.top_project ? "Mostly on " : ""}${top.top_project ? `<b>${esc(top.top_project)}</b>` : ""}.</p>` : ""}` });

  if (sum(sumHours)) {
    const max = Math.max(...sumHours), night = [22, 23, 0, 1, 2, 3].reduce((a, h) => a + sumHours[h], 0) / sum(sumHours);
    cards.push({ flat: "#ffe14d", html: () => `
      <p class="s-kick a">Your peak hour</p>
      <p class="s-big a" style="--fs:34cqw;--d:.1s">${peakHour % 12 || 12}<small>${peakHour < 12 ? "AM" : "PM"}</small></p>
      <div class="hbars a" ${d(.2)}>${sumHours.map((v, i) => `<i class="${i === peakHour ? "pk" : ""}" style="height:${Math.max(3, v / max * 100)}%"></i>`).join("")}</div>
      <div class="hlabels a" ${d(.2)}><span>12a</span><span>6a</span><span>12p</span><span>6p</span><span>12a</span></div>
      <p class="s-p a" ${d(.35)}>${night > .25 ? `<b>${Math.round(night * 100)}%</b> of your activity came after 10 PM.` : peakHour < 12 ? "You do your best work before lunch." : peakHour < 18 ? "Afternoons are when you hit your stride." : "Evenings are when things click."} <b>${DAYS[peakDay]}</b> was your busiest day of the week.</p>` });
  }

  if (D.streak.longest > 1) cards.push({ fluid: PAL.candy, html: () => `
    <p class="s-kick a">Longest streak</p>
    <p class="s-big a" style="--fs:44cqw;--d:.1s"><span data-count="${D.streak.longest}" data-fmt="full">${D.streak.longest}</span></p>
    <h2 class="s-h a" ${d(.2)}>days in a row.</h2>
    <p class="s-p a" ${d(.35)}>${niceDate(D.streak.start)} to ${niceDate(D.streak.end)}, without missing a day.${D.streak.current > 1 ? ` You're on a <b>${D.streak.current}-day streak</b> right now.` : ""}</p>` });

  if (tot.tokens) cards.push({ fluid: PAL.sun, html: () => `
    <p class="s-kick a">Tokens processed</p>
    <p class="s-big a" style="${fitBig(compact(tot.tokens))};--d:.1s"><span data-count="${tot.tokens}" data-fmt="compact">${compact(tot.tokens)}</span></p>
    <p class="s-p a" ${d(.3)}>About <b>${compact(tot.tokens / 780000)}×</b> the length of <i>War and Peace</i>, read and reasoned over by your agents.</p>
    ${tot.cost >= 1 ? `<p class="s-p a" ${d(.4)}>At API prices, Claude Code alone would have cost <b>$${full(tot.cost)}</b>.</p>` : ""}` });

  if (D.models.length) cards.push({ flat: "#ffa8c8", dur: 8000, html: () => `
    <p class="s-kick a">Your top models</p>
    <ol class="rank">${D.models.slice(0, 5).map((m, i) => `<li class="a" ${d(.1 + i * .07)}><span class="n">${i + 1}</span><i class="dotc" style="--c:${color(m.tool)}"></i><span class="nm">${esc(prettyModel(m.name))}</span><span class="v">${compact(m.count)}</span></li>`).join("")}</ol>
    <p class="s-note a" ${d(.5)}>Ranked by how many of your prompts each one answered.</p>` });

  if (D.projects.length) cards.push({ flat: "#c8f36a", dur: 8000, html: () => `
    <p class="s-kick a">Where the work went</p>
    <ol class="rank">${D.projects.slice(0, 5).map((p, i) => `<li class="a" ${d(.1 + i * .07)}><span class="n">${i + 1}</span><i></i><span class="nm">${esc(p.name)}</span><span class="v">${plural(p.sessions, "session")}</span></li>`).join("")}</ol>` });

  let art = null;
  cards.push({ flat: "#ffffff", cls: "paper", dur: 8000, html: () => `
    <canvas class="px" width="${72 * 6}" height="${128 * 6}" aria-label="Pixel art made from your year"></canvas>
    <div class="px-cap a" ${d(.6)}>
      <p class="s-kick">Your year in pixels</p>
      <p class="s-p">Each stroke is one of your tools, sized by how much you used it. Nobody else gets this exact picture.</p>
      <div class="px-legend">${tools.slice(0, 6).map(t => `<span><i style="--c:${t.color}"></i>${esc(t.name)}</span>`).join("")}</div>
      <button class="story-btn sm" data-act="saveart">Save art</button>
    </div>`,
    after: el => { art = pixelArt(el.querySelector(".px"), 72, 128, [.22, .52]); art.reveal(); },  // keep clear of the caption
    saveArt: () => art && download(art.png(), fileName("pixels")) });

  cards.push({ fluid: PAL.allout, cls: "center", html: () => `
    <p class="s-kick a">Your AI coding personality</p>
    <h1 class="s-title a" style="font-size:13cqw;--d:.1s">${esc(D.archetype.title)}</h1>
    <p class="s-p a" ${d(.3)}>${esc(D.archetype.blurb)}</p>
    ${D.archetype.traits.length ? `<div class="s-chips a" ${d(.45)}>${D.archetype.traits.map(t => `<span class="s-chip">also ${esc(t.replace(/^The /, "the "))}</span>`).join("")}</div>` : ""}` });

  cards.push({ flat: "#a7e5ee", cls: "sumcard", dur: 12000, html: () => `
    <div class="a">${summaryHTML("storySummary")}</div>
    <div class="story-actions a" ${d(.3)}><button class="story-btn" data-act="save">Save image</button><button class="story-btn ghost" data-act="details">Full breakdown</button></div>`,
    after: el => pixelArt(el.querySelector(".sum-art canvas"), 128, 72).draw(1) });

  return cards.map(c => ({ dur: 6500, ...c }));
}

/* ---------- the player ---------- */
const Story = (() => {
  const svg = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
  const ICON = { pause: svg("M8 5v14M16 5v14"), play: svg("M7 5l12 7-12 7z"), close: svg("M6 6l12 12M18 6L6 18"),
    prev: svg("M15 5l-7 7 7 7"), next: svg("M9 5l7 7-7 7") };
  const root = document.createElement("div");
  root.className = "story"; root.hidden = true;
  root.setAttribute("role", "dialog"); root.setAttribute("aria-modal", "true"); root.setAttribute("aria-label", `AI Recap ${D.label} story`);
  root.innerHTML = `<div class="story-wrap">
    <button class="story-step" data-act="prev" aria-label="Previous card">${ICON.prev}</button>
    <div class="story-frame" tabindex="-1">
      <canvas class="story-bg" aria-hidden="true"></canvas>
      <div class="story-flat"></div>
      <div class="story-bars" aria-hidden="true"></div>
      <div class="story-top"><span>AI Recap · ${esc(D.label)}</span><span class="ctl">
        <button class="story-ic" data-act="pause" aria-label="Pause">${ICON.pause}</button>
        <button class="story-ic" data-act="close" aria-label="Close story">${ICON.close}</button></span></div>
      <div class="story-stage" aria-live="polite"></div>
    </div>
    <button class="story-step" data-act="next" aria-label="Next card">${ICON.next}</button>
  </div>`;
  document.body.appendChild(root);
  const frame = root.querySelector(".story-frame"), stage = root.querySelector(".story-stage");
  const bars = root.querySelector(".story-bars"), flat = root.querySelector(".story-flat"), bg = root.querySelector(".story-bg");
  const pauseBtn = root.querySelector('[data-act="pause"]');
  const [prevBtn, nextBtn] = root.querySelectorAll(".story-step");
  let cards = null, idx = 0, elapsed = 0, userPaused = false, held = false, raf = 0, last = 0, opener = null, fl;

  function show(i) {
    idx = Math.max(0, Math.min(cards.length - 1, i));
    elapsed = 0;
    const c = cards[idx];
    flat.style.setProperty("--flat", c.flat || "transparent");
    flat.classList.toggle("show", !!c.flat);
    if (c.fluid) {
      if (fl) { fl.set(c.fluid, AMP); if (reduce) fl.frame(0, 1e4); } else bg.style.background = cssFluid(c.fluid);
    }
    stage.innerHTML = `<div class="scard ${c.cls || ""}">${c.html()}</div>`;
    const el = stage.firstElementChild;
    requestAnimationFrame(() => { el.classList.add("on"); el.querySelectorAll("[data-count]").forEach(countUp); c.after?.(el); });
    [...bars.children].forEach((b, j) => { b.firstElementChild.style.transform = `scaleX(${j < idx ? 1 : 0})`; });
    prevBtn.disabled = idx === 0;
    nextBtn.disabled = idx === cards.length - 1;
  }
  const next = () => { if (idx < cards.length - 1) show(idx + 1); };
  const prev = () => show(idx - 1);

  function loop(now) {
    const dt = Math.min(64, now - (last || now)); last = now;
    const c = cards[idx];
    if (!userPaused && !held && !reduce) {
      elapsed += dt;
      if (elapsed >= c.dur) { if (idx < cards.length - 1) { show(idx + 1); } else elapsed = c.dur; }
    }
    const bar = bars.children[idx]?.firstElementChild;
    if (bar) bar.style.transform = `scaleX(${reduce ? 1 : Math.min(1, elapsed / cards[idx].dur)})`;
    if (fl && !reduce && !cards[idx].flat) fl.frame(now / 1000, dt);
    raf = requestAnimationFrame(loop);
  }

  function setPaused(p) {
    userPaused = p;
    pauseBtn.innerHTML = p ? ICON.play : ICON.pause;
    pauseBtn.setAttribute("aria-label", p ? "Play" : "Pause");
  }

  function open(i = 0) {
    if (!cards) {
      cards = storyCards();
      bars.innerHTML = cards.map(() => "<i><b></b></i>").join("");
      fl = fluid(bg);
    }
    opener = document.activeElement;
    root.hidden = false;
    document.body.classList.add("story-open");  // the page's own gradient pauses underneath
    setPaused(false);
    show(i);
    if (fl) fl.frame(performance.now() / 1000, 1e4);
    requestAnimationFrame(() => root.classList.add("open"));
    frame.focus({ preventScroll: true });
    if (!raf) { last = 0; raf = requestAnimationFrame(loop); }
  }

  function close() {
    root.classList.remove("open");
    document.body.classList.remove("story-open");
    cancelAnimationFrame(raf); raf = 0;
    setTimeout(() => { root.hidden = true; }, 350);
    opener?.focus?.({ preventScroll: true });
  }

  // Tap the left third to go back, anywhere else to go forward; press and hold to pause.
  let holdTimer = 0, wasHeld = false;
  frame.addEventListener("pointerdown", e => {
    if (e.target.closest("button")) return;
    wasHeld = false;
    holdTimer = setTimeout(() => { held = wasHeld = true; }, 220);
  });
  frame.addEventListener("pointerup", e => {
    if (e.target.closest("button")) return;
    clearTimeout(holdTimer); held = false;
    if (wasHeld) return;
    const r = frame.getBoundingClientRect();
    if (e.clientX - r.left < r.width * .3) prev(); else next();
  });
  frame.addEventListener("pointercancel", () => { clearTimeout(holdTimer); held = false; });
  frame.addEventListener("contextmenu", e => e.preventDefault());

  root.addEventListener("click", e => {
    const btn = e.target.closest("[data-act]");
    if (!btn) { if (e.target === root || e.target.classList.contains("story-wrap")) close(); return; }
    const act = btn.dataset.act;
    if (act === "close") close();
    if (act === "pause") setPaused(!userPaused);
    if (act === "prev") prev();
    if (act === "next") next();
    if (act === "saveart") cards[idx].saveArt?.();
    if (act === "save") { setPaused(true); saveImage(document.getElementById("storySummary"), btn, "story"); }
    if (act === "details") { close(); secs[1]?.scrollIntoView(); }
  });

  addEventListener("keydown", e => {
    if (root.hidden) return;
    if (e.key === "Tab") {  // keep focus inside the dialog
      const f = [...root.querySelectorAll("button:not([disabled])")].filter(b => b.offsetParent);
      if (!f.length) return;
      if (e.shiftKey && (document.activeElement === f[0] || document.activeElement === frame)) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
      return;
    }
    const onButton = e.target.closest?.("button");
    if (e.key === "Escape") close();
    else if (e.key === "ArrowRight") next();
    else if (e.key === "ArrowLeft") prev();
    else if (e.key === " " && !onButton) setPaused(!userPaused);
    else if (!["ArrowDown", "ArrowUp", "PageDown", "PageUp", " "].includes(e.key)) return;
    e.preventDefault(); e.stopImmediatePropagation();  // don't scroll the page underneath
  }, true);

  const deepLink = location.hash.match(/^#story(?:-(\d+))?$/);
  if (deepLink) requestAnimationFrame(() => open(+(deepLink[1] || 0)));
  return { open, close };
})();
