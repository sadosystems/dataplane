// Dataplane assembly: a 2D composite of pre-rendered layers. Every settled state is a true render; cut-outs only exist for the few
// frames a part is in flight, and the plate underneath is swapped on the frame it lands. Nothing here is physical on purpose:
// parts appear oversized, smack down in a few frames, and each hit knocks the whole board down a little on a damped spring.
(() => {
  // Three stacked canvases inside one moving rig, so that almost nothing is ever repainted:
  //   base   the plate for the current state        repainted only when a part lands
  //   shade  the carrier as shaded by the hat       painted once; faded in with CSS opacity, which the compositor does for free
  //   top    the hat before its screws, and whatever part is in flight      repainted only on in-flight frames
  //   fx     the stars and dust thrown out by a landing                     repainted only while some are alive
  // The bounce is a CSS transform on the rig. A frame of plain bouncing touches no canvas at all.
  const L = window.LAYERS, $ = id => document.getElementById(id), rig = $("rig"), cv = $("stage"), cvShade = $("shade"), cvTop = $("top"), cvFx = $("fx"), cvGa = $("gleamA"), cvGb = $("gleamB");
  const base = cv.getContext("2d"), shade = cvShade.getContext("2d"), ctx = cvTop.getContext("2d"), fx = cvFx.getContext("2d"), ga = cvGa.getContext("2d"), gb = cvGb.getContext("2d");

  // ---- tuning (times in seconds, sizes in layer pixels) -------------------------------------------------------------------------
  const FLY = 0.11;                                   // from appearing to impact
  const SPRING = { hz: 5.5, damping: 0.26 };          // board bounce after each hit
  // Two phrases with one tempo: four small parts STAGGER apart, then the big one GAP after the last of them.
  //   standoff standoff standoff standoff  BOARD   ...REST...   screw screw screw screw  CONNECTOR
  const START = 0.10, STAGGER = 0.13, GAP = 0.555, REST = 0.61;
  const BOARD = START + 3 * STAGGER + GAP, SWEEP = BOARD + REST, CONNECTOR = SWEEP + 3 * STAGGER + GAP;
  const HATSHADE = { before: 0.18, after: 0.07 };     // the carrier takes on the hat's shadow from this long before the hat lands to this long after
  const GLEAM = { on: false, px: 7 };                 // the gold's gleam slides with the bounce: board travel, in px, per step of pre-rendered gleam (3 mm)
  const SHADOW = { lead: 0.10, alpha: 0.6 };          // screws only: how long before the fly-in the landing shadow shows, and how dark it gets
  const FX = { on: true };                            // little clay stars thrown from the points of contact, sized by the weight of the hit
  const PARTS = [
    ...L.standoffs.map((s, k) => ({ kind: "standoff", k, sprite: s, land: START + STAGGER * k, scale: 1.4, lift: 42, hit: 260, ticks: 6, reach: 46 })),
    { kind: "hat", sprite: L.hatns, land: BOARD, scale: 1.06, lift: 65, hit: 1150, ticks: 14, reach: 0 },
    // the closing sweep: the four screws clockwise from back-left, then the ribbon
    ...[0, 1, 2, 3, "ribbon"].map((k, i) => k === "ribbon"
      ? { kind: "ribbon", sprite: L.ribbon, land: CONNECTOR, scale: 1, lift: 95, hit: 620, ticks: 9, reach: 0 }
      : { kind: "screw", k, sprite: L.screws[k], land: SWEEP + STAGGER * i, scale: 1.5, lift: 42, hit: 200, ticks: 5, reach: 34 }),
  ];
  const END = CONNECTOR + 0.95;                       // total length

  // ---- assets ---------------------------------------------------------------------------------------------------------------
  const img = {}, load = (key, src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => { img[key] = i; ok(); }; i.onerror = no; i.src = "assets/" + src; });
  const ready = Promise.all([...Object.entries(L.plates).map(([k, s]) => load(k, s)), load("hatns", L.hatns.src), load("stars", L.stars.src), load("ribbon", L.ribbon.src), load("ribfront", L.ribfront.src), ...Object.entries(GLEAM.on && L.gleam || {}).map(([k, g]) => load("gleam" + k, g.src)), ...L.screws.map((s, k) => load("sc" + k, s.src)), ...L.standoffs.map((s, k) => load("so" + k, s.src))]);
  const key = p => ({ standoff: "so" + p.k, screw: "sc" + p.k, hat: "hatns", ribbon: "ribbon" })[p.kind];

  // board offset at time t: a damped spring kicked downwards at every impact (stepped from zero, so any t gives the same frame)
  function bounce(t) {
    const w = 2 * Math.PI * SPRING.hz, dt = 1 / 480, S = bounce.state;
    if (t < S.s) { S.s = 0; S.y = 0; S.v = 0; S.i = 0; }                             // replay or a jump back: start over
    for (; S.s < t; S.s += dt) {
      while (S.i < HITS.length && HITS[S.i].land <= S.s) S.v += HITS[S.i++].hit;
      S.v += (-w * w * S.y - 2 * SPRING.damping * w * S.v) * dt; S.y += S.v * dt;
    }
    return S.y;
  }

  // What is drawn each frame is not the decoded <img> but a bitmap made once per canvas size: already decoded, already scaled to the
  // canvas's own pixels and warmed up, so swapping plates mid-animation costs a blit, not a decode plus a 2351-px-wide resample.
  let bmp = {};
  const put = (c, k, x, y) => { const i = img[k]; c.drawImage(bmp[k] || i, x, y, i.naturalWidth || i.width, i.naturalHeight || i.height); };
  const wipe = c => { c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, cv.width, cv.height); const k = cv.width / L.w; c.setTransform(k, 0, 0, k, 0, 0); };
  async function prepare() {
    const k = cv.width / L.w, next = {};
    if (typeof createImageBitmap === "function") await Promise.all(Object.entries(img).map(async ([key, i]) => {
      try { next[key] = key === "stars" ? await createImageBitmap(i) : await createImageBitmap(i, { resizeWidth: Math.max(1, Math.round(i.naturalWidth * k)), resizeHeight: Math.max(1, Math.round(i.naturalHeight * k)), resizeQuality: "high" }); } catch (e) {}
    }));
    for (const b of Object.values(bmp)) if (b.close) b.close();
    bmp = next; drawnBase = drawnTop = ""; base.setTransform(1, 0, 0, 1, 0, 0);
    for (const b of Object.values(bmp)) base.drawImage(b, 0, 0, 1, 1);              // first use uploads the texture: do it now, not mid-animation
    wipe(base); wipe(ctx); wipe(fx); wipe(ga); wipe(gb); gleamNow = ["", "", -1, -1]; wipe(shade); put(shade, "ghost", 0, 0);
  }

  bounce.state = { s: 0, y: 0, v: 0, i: 0 }; const HITS = [...PARTS].sort((a, b) => a.land - b.land);

  // A screw's landing shadow: a soft dark blot on the spot it is about to hit, there a moment before the screw and tightening as it
  // closes in. Not a real shadow, just the game convention for "something lands here".
  function landShadow(p, t) {
    const v = Math.min(Math.max((t - (p.land - FLY - SHADOW.lead)) / (FLY + SHADOW.lead), 0), 1), sp = p.sprite, k = 1.7 - 0.6 * v;
    const rx = sp.w * 0.62 * k, ry = sp.h * 0.5 * k, g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1), a = SHADOW.alpha * Math.min(1, v * 2.5);
    g.addColorStop(0, "rgba(0,0,0," + a.toFixed(3) + ")"); g.addColorStop(0.45, "rgba(0,0,0," + (a * 0.55).toFixed(3) + ")"); g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.save(); ctx.translate(sp.cx, sp.cy + sp.h * 0.12); ctx.scale(rx, ry); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, 1, 0, 2 * Math.PI); ctx.fill(); ctx.restore();
  }
  function sprite(p, t) {                               // a part in flight: oversized and high, closing in fast
    if (p.kind === "screw") { landShadow(p, t); if (t < p.land - FLY) return; }
    const u = Math.min(Math.max((t - (p.land - FLY)) / FLY, 0), 1), e = u * u, s = p.scale + (1 - p.scale) * e, sp = p.sprite;
    ctx.save(); ctx.globalAlpha = Math.min(1, u * 5 + 0.25);
    ctx.translate(sp.cx, sp.cy - p.lift * (1 - e)); ctx.scale(s, s); ctx.translate(-sp.cx, -sp.cy);
    put(ctx, key(p), sp.x, sp.y); ctx.restore();
    if (p.kind === "ribbon") put(ctx, "ribfront", L.ribfront.x, L.ribfront.y);      // the headers' near walls, back over the plugs dropping into them
  }

  // ---- impact stars and dust -------------------------------------------------------------------------------------------------------
  // Where each part actually touches down: a standoff's foot, under a screw's head, the hat on its four standoffs, the ribbon's plug ends.
  function contacts(p) {
    const sp = p.sprite;
    if (p.kind === "standoff") return [[sp.cx, sp.y + sp.h - 14]];
    if (p.kind === "screw") return [[sp.cx, sp.cy + sp.h * 0.18]];
    if (p.kind === "hat") return L.screws.map(s => [s.cx, s.cy + s.h * 0.18]);
    return [0.3, 0.78].flatMap(fy => [0.1, 0.9].map(fx_ => [sp.x + sp.w * fx_, sp.y + sp.h * fy]));
  }
  function rng(seed) { return () => { seed = (seed + 0x6D2B79F5) | 0; let x = Math.imul(seed ^ (seed >>> 15), 1 | seed); x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x; return ((x ^ (x >>> 14)) >>> 0) / 4294967296; }; }
  const HEAVIEST = Math.max(...PARTS.map(p => p.hit));
  PARTS.forEach((p, n) => {                           // every burst is fixed up front, so any instant always draws the same picture
    const w = Math.sqrt(p.hit / HEAVIEST), r = rng(977 * (n + 1)), bits = [], pts = contacts(p), share = 1 / Math.sqrt(pts.length);      // a part touching down in four places splits its burst between them
    for (const [x, y] of pts) {
      for (let i = 0, m = Math.max(1, Math.round((2 + 3 * w) * share / 2)); i < m; i++) {
        let a = (i + r()) / m * 2 * Math.PI, dx = Math.cos(a), dy = Math.sin(a) * 0.8 - 0.25;
        if (p.kind === "ribbon") { a = 0.2 + 0.95 * r(); dx = (x < p.sprite.cx ? -1 : 1) * Math.cos(a); dy = Math.sin(a); }      // squeezed out of the mating faces: away to the sides and down
        bits.push({ x, y, dx, dy, reach: (30 + 95 * w) * (0.65 + 0.6 * r()), size: (7.5 + 16.5 * w) * (0.75 + 0.45 * r()),
                    spin: (r() < 0.5 ? -1 : 1) * (5 + 6 * r()), rot: r() * 6.28, color: Math.floor(r() * L.stars.colors) });
      }
    }
    p.fx = { life: 0.30 + 0.24 * w, bits };
  });
  // A click on the board replays the animation, and throws a puff of the same stars out from under the pointer as it does.
  let puff = null;
  function poke(e) {
    const box = cvFx.getBoundingClientRect(), x = (e.clientX - box.left) * L.w / box.width, y = (e.clientY - box.top) * L.h / box.height, bits = [], m = Math.random() < 0.5 ? 2 : 3;
    for (let i = 0; i < m; i++) {
      const a = (i + Math.random()) / m * 2 * Math.PI;
      bits.push({ x, y, dx: Math.cos(a), dy: Math.sin(a) * 0.8 - 0.25, reach: 105 * (0.65 + 0.6 * Math.random()), size: 21 * (0.75 + 0.45 * Math.random()),
                  spin: (Math.random() < 0.5 ? -1 : 1) * (5 + 6 * Math.random()), rot: Math.random() * 6.28, color: Math.floor(Math.random() * L.stars.colors) });
    }
    puff = { land: 0, fx: { life: 0.5, bits } };      // "lands" at time 0: the replay starts the clock again
  }
  function burst(p, t) {
    const u = (t - p.land) / p.fx.life; if (u < 0 || u >= 1) return;
    const out = 1 - (1 - u) ** 3, S = L.stars, sheet = bmp.stars || img.stars;          // fast out of the contact point, then coasting
    for (const b of p.fx.bits) {                                                    // pop out, turn, shrink away
      const s = b.size * (u < 0.15 ? 0.45 + 0.55 * u / 0.15 : 1 - ((u - 0.15) / 0.85) ** 2) / S.fill; if (s <= 0.5) continue;
      const turn = (b.rot + b.spin * (t - p.land)) / (2 * Math.PI), f = Math.floor((turn - Math.floor(turn)) * S.frames) % S.frames;      // the pre-rendered turn, a step at a time
      fx.globalAlpha = u > 0.8 ? (1 - u) / 0.2 : 1;
      fx.drawImage(sheet, f * S.cell, b.color * S.cell, S.cell, S.cell, b.x + b.dx * b.reach * out - s, b.y + b.dy * b.reach * out + 17 * u * u - s, 2 * s, 2 * s);
    }
    fx.globalAlpha = 1;
  }

  const so = PARTS.filter(p => p.kind === "standoff"), sc = PARTS.filter(p => p.kind === "screw"), hat = PARTS.find(p => p.kind === "hat"), rib = PARTS.find(p => p.kind === "ribbon");
  const sweep = [...sc, rib], flying = t => PARTS.filter(p => t >= p.land - FLY - (p.kind === "screw" ? SHADOW.lead : 0) && t < p.land);
  let drawnOnce = false, drawnBase = "", drawnTop = "", shadeNow = -1, fxLive = false, gleamNow = ["", "", -1, -1];
  // The three wordmark bars start grey and blink into colour when the ribbon seats, top to bottom, 0.06 s apart. Each flickers twice
  // before it stays on (0.2 s), so the three flickers overlap.
  const LIT = [CONNECTOR, CONNECTOR + 0.06, CONNECTOR + 0.12], bars = document.querySelectorAll ? [...document.querySelectorAll("#marks svg")] : [], litNow = [];
  function lights(t) {
    bars.forEach((s, i) => { const d = t - LIT[i], on = d >= 0 && (d < 0.05 || (d >= 0.10 && d < 0.14) || d >= 0.20); if (on !== litNow[i]) { litNow[i] = on; s.classList.toggle("lit", on); } });
  }
  function draw(t) {
    lights(t);
    if (!drawnOnce) { drawnOnce = true; rig.style.background = "none"; }      // the inlined low-res stand-in has done its job
    rig.style.transform = "translate3d(0," + (bounce(t) * cv.clientWidth / L.w).toFixed(2) + "px,0)";
    const n = sweep.filter(p => t >= p.land).length, hatOn = t >= hat.land && n === 0, fly = flying(t);      // n: how many of the closing five have landed
    // base: a true render for every count of standoffs, then one of the whole assembly for every step of the closing sweep
    const plate = n > 0 ? ["a1", "b2", "b3", "b4", "final"][n - 1] : ["bare", "s1", "s2", "s3", "standoffs"][so.filter(p => t >= p.land).length];
    if (plate + "@" + cv.width !== drawnBase) { wipe(base); put(base, plate, 0, 0); drawnBase = plate + "@" + cv.width; }
    // shade: the carrier takes on the hat's shadow as the hat arrives (the sweep's plates already have it)
    const uh = n > 0 ? 0 : Math.min(Math.max((t - (hat.land - HATSHADE.before)) / (HATSHADE.before + HATSHADE.after), 0), 1);
    if (uh !== shadeNow) { cvShade.style.opacity = uh.toFixed(3); shadeNow = uh; }
    // top: the hat while it has no screws, plus anything in flight
    const top = fly.length ? "" : (hatOn ? "hat" : "empty") + "@" + cv.width;
    if (fly.length || top !== drawnTop) {
      wipe(ctx); if (hatOn) put(ctx, "hatns", L.hatns.x, L.hatns.y);
      for (const p of fly) sprite(p, t);
      drawnTop = top;
    }
    // gleam: once the hat is down, the gold's highlight rides the spring. Two layers: the nearer pre-rendered position at full strength
    // (nothing, when that is the resting one already in the plate) and the next one out fading in over it.
    if (GLEAM.on) {
      const pos = t >= hat.land ? Math.max(-3, Math.min(3, bounce(t) / GLEAM.px)) : 0, sg = pos < 0 ? -1 : 1, m = Math.min(Math.abs(pos), 2.999), i = Math.floor(m), f = m - i;
      const lo = i > 0 ? "gleam" + sg * i : "", hi = f > 0.004 ? "gleam" + sg * (i + 1) : "", show = (c, k) => { wipe(c); if (k) put(c, k, L.gleam[k.slice(5)].x, L.gleam[k.slice(5)].y); };
      if (lo + "@" + cv.width !== gleamNow[0]) { show(ga, lo); gleamNow[0] = lo + "@" + cv.width; }
      if (hi && hi + "@" + cv.width !== gleamNow[1]) { show(gb, hi); gleamNow[1] = hi + "@" + cv.width; }
      const oa = lo ? 1 : 0, ob = hi ? f : 0;
      if (oa !== gleamNow[2]) { cvGa.style.opacity = oa; gleamNow[2] = oa; }
      if (ob !== gleamNow[3]) { cvGb.style.opacity = ob.toFixed(3); gleamNow[3] = ob; }
    }
    // fx: stars and dust from each landing, for as long as any are alive
    const live = FX.on ? [...PARTS, puff].filter(p => p && t >= p.land && t < p.land + p.fx.life) : [];
    if (live.length || fxLive) { wipe(fx); for (const p of live) burst(p, t); fxLive = live.length > 0; }
  }

  function fit() { const w = Math.min(Math.round(cv.clientWidth * (window.devicePixelRatio || 1)), L.w); for (const c of [cv, cvShade, cvTop, cvFx, cvGa, cvGb]) { c.width = w; c.height = Math.round(w * L.h / L.w); } }

  let raf = 0, t0 = 0, now = END;
  const SPEED = Math.max(0.01, parseFloat(new URLSearchParams(location.search).get("speed")) || 1);      // ?speed=0.1 plays in slow motion, for checking
  const STATS = new URLSearchParams(location.search).has("stats"), btn = STATS ? rig.parentNode.appendChild(Object.assign(document.createElement("p"), { style: "margin:10px 0 0;color:#888;font:12px/1.4 ui-monospace,monospace;text-align:center" })) : null;      // the ?stats readout: only exists when asked for let prev = 0, gaps = [];
  function frame(ms) {
    if (STATS && prev) gaps.push([ms - prev, (ms - t0) / 1000]); prev = ms;
    now = Math.min((ms - t0) / 1000 * SPEED, END); draw(now);
    if (now < END) raf = requestAnimationFrame(frame);
    else if (STATS && gaps.length) {                  // ?stats: frame pacing of the run just finished, shown on the button itself
      const med = gaps.map(g => g[0]).sort((a, b) => a - b)[gaps.length >> 1], slow = gaps.filter(g => g[0] > med * 1.5);
      btn.textContent = `${gaps.length} frames · typical ${med.toFixed(1)} ms · worst ${Math.max(...gaps.map(g => g[0])).toFixed(1)} ms · ${slow.length} late` + (slow.length ? " at " + slow.slice(0, 6).map(g => g[1].toFixed(2) + "s").join(", ") : "");
    }
  }
  function play() { cancelAnimationFrame(raf); prev = 0; gaps = []; t0 = performance.now(); raf = requestAnimationFrame(frame); }

  ready.then(async () => {
    fit(); await prepare();
    let rz = 0; addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(async () => { fit(); await prepare(); draw(now); }, 150); });
    const fixed = new URLSearchParams(location.search).get("t");              // ?t=1.52 shows that instant as a still
    if (fixed !== null) { now = parseFloat(fixed); draw(now); return; }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { draw(END); } else play();
    rig.addEventListener("click", e => { poke(e); play(); });
  });
})();
