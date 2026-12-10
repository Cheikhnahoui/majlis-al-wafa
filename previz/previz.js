/* مجلس الوفاء — Animatic engine
 * Reads data/*.json, draws the majlis as SVG, and drives a virtual camera
 * along the shot list in sync with the real recitation audio.
 */
(async function () {
  const [shotsDoc, poem, cast] = await Promise.all(
    ["../data/shots.json", "../data/poem.json", "../data/characters.json"].map((u) => fetch(u).then((r) => r.json()))
  );
  const SHOTS = shotsDoc.shots, DUR = shotsDoc.duration, OFF = shotsDoc.audio_offset;

  // Production details (shot list, shot overlay) are shown only with ?dev in the URL.
  if (new URLSearchParams(location.search).has("dev")) {
    document.querySelectorAll(".dev-only").forEach((el) => (el.hidden = false));
    document.body.classList.add("dev");
    document.getElementById("hudToggle").checked = true;
  }
  const byId = Object.fromEntries(cast.characters.map((c) => [c.id, c]));

  /* ——— layout (stage units, 1920×1080) ——— */
  const SEAT_X = { ibrahim_niass: 1560, mohamedou_nahwi: 1250, mohamed_hafiz_nahwi: 670, khalil_nahwi: 360 };
  const SEAT_HEAD_Y = 470, SEAT_R = 70;
  const MUSHRI = { x: 960, headY: 392, r: 80 };

  /* ——— helpers ——— */
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmt = (t) => { const m = Math.floor(t / 60), s = t - m * 60; return `${m}:${s.toFixed(1).padStart(4, "0")}`; };
  const ease = { inOutSine: (k) => 0.5 - Math.cos(Math.PI * k) / 2, smooth: (k) => k * k * (3 - 2 * k) };
  const lerp = (a, b, k) => a + (b - a) * k;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  function faceSVG(c, cx, cy, r, ringId) {
    const { x, y, size } = c.face_crop, [w, h] = c.reference_size, id = "clip-" + c.id;
    return `
      <clipPath id="${id}"><circle cx="${x + size / 2}" cy="${y + size / 2}" r="${size / 2}"/></clipPath>
      <circle cx="${cx}" cy="${cy}" r="${r + 7}" fill="url(#goldRing)"/>
      <svg x="${cx - r}" y="${cy - r}" width="${2 * r}" height="${2 * r}" viewBox="${x} ${y} ${size} ${size}">
        <image href="../${c.reference}" width="${w}" height="${h}" clip-path="url(#${id})" preserveAspectRatio="none"/>
      </svg>
      ${ringId ? `<circle id="${ringId}" cx="${cx}" cy="${cy}" r="${r + 14}" fill="none" stroke="#ffd98a" stroke-width="5" opacity="0"/>` : ""}`;
  }

  function seatedSheikh(c) {
    const x = SEAT_X[c.id], w = c.wardrobe, top = SEAT_HEAD_Y + SEAT_R - 14;
    return `<g class="char" id="char-${c.id}">
      <ellipse cx="${x}" cy="652" rx="190" ry="26" fill="#000" opacity=".28"/>
      <g class="body">
        <path d="M${x - 78},${top} Q${x - 150},${top + 40} ${x - 172},640 L${x + 172},640 Q${x + 150},${top + 40} ${x + 78},${top} Z" fill="${w.robe_color}"/>
        <ellipse cx="${x}" cy="636" rx="185" ry="30" fill="${w.robe_color}"/>
        <path d="M${x - 40},${top + 2} L${x},${top + 92} L${x + 40},${top + 2}" fill="none" stroke="${w.trim_color}" stroke-width="7"/>
        <path d="M${x - 150},600 Q${x},560 ${x + 150},600" fill="none" stroke="#00000022" stroke-width="10"/>
      </g>
      <g class="head" style="transform-origin:${x}px ${SEAT_HEAD_Y + SEAT_R}px">${faceSVG(c, x, SEAT_HEAD_Y, SEAT_R)}</g>
      <text x="${x}" y="700" text-anchor="middle" class="nameplate">${esc(c.name)}</text>
    </g>`;
  }

  function standingMushri(c) {
    const { x, headY, r } = MUSHRI, w = c.wardrobe, top = headY + r - 16;
    return `<g class="char" id="char-${c.id}">
      <ellipse cx="${x}" cy="1012" rx="200" ry="30" fill="#000" opacity=".35"/>
      <g class="body">
        <path d="M${x - 92},${top} Q${x - 175},${top + 70} ${x - 200},1005 L${x + 200},1005 Q${x + 175},${top + 70} ${x + 92},${top} Z" fill="${w.robe_color}"/>
        <path d="M${x - 46},${top + 4} L${x},${top + 120} L${x + 46},${top + 4}" fill="none" stroke="${w.trim_color}" stroke-width="8"/>
        <rect class="dev-mark" x="${x - 70}" y="${top + 140}" width="140" height="150" rx="6" fill="none" stroke="${w.trim_color}" stroke-width="5" stroke-dasharray="14 8"/>
        <path d="M${x - 120},${top + 250} Q${x},${top + 300} ${x + 120},${top + 250}" fill="none" stroke="#00000018" stroke-width="14"/>
      </g>
      <g class="head" style="transform-origin:${x}px ${headY + r}px">${faceSVG(c, x, headY, r, "speakRing")}</g>
    </g>`;
  }

  function lantern(x, y, cls) {
    return `<g>
      <line x1="${x}" y1="0" x2="${x}" y2="${y - 50}" stroke="#5a4426" stroke-width="3"/>
      <circle class="lantern-glow ${cls}" cx="${x}" cy="${y}" r="150" fill="url(#lanternGlow)"/>
      <path d="M${x - 26},${y - 50} L${x + 26},${y - 50} L${x + 36},${y} L${x + 22},${y + 52} L${x - 22},${y + 52} L${x - 36},${y} Z" fill="#7a5527" stroke="#e2b663" stroke-width="3"/>
      <path d="M${x - 20},${y - 38} L${x + 20},${y - 38} L${x + 26},${y} L${x + 15},${y + 40} L${x - 15},${y + 40} L${x - 26},${y} Z" fill="#ffd27a" opacity=".85"/>
      <path d="M${x},${y - 38} V${y + 40} M${x - 26},${y} H${x + 26}" stroke="#7a5527" stroke-width="3"/>
    </g>`;
  }

  function arch(cx, w, top, bottom, fill, extra = "") {
    const hw = w / 2, spring = top + w * 0.55;
    return `<path d="M${cx - hw},${bottom} V${spring} Q${cx - hw},${top + w * 0.12} ${cx},${top} Q${cx + hw},${top + w * 0.12} ${cx + hw},${spring} V${bottom} Z" fill="${fill}" ${extra}/>`;
  }

  const motes = Array.from({ length: 14 }, (_, i) => {
    const x = 880 + ((i * 53) % 170), y = 420 + ((i * 97) % 220);
    return `<circle class="mote" cx="${x}" cy="${y}" r="${1.5 + (i % 3)}" fill="#ffe6b0" style="animation-delay:-${(i * 0.73).toFixed(2)}s"/>`;
  }).join("");

  /* ——— the majlis ——— */
  $("stage").innerHTML = `
  <svg viewBox="0 0 1920 1080" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7a5a34"/><stop offset=".55" stop-color="#b88c55"/><stop offset="1" stop-color="#8e6a3e"/></linearGradient>
      <radialGradient id="centerGlow" cx=".5" cy=".42" r=".6"><stop offset="0" stop-color="#fff3cf"/><stop offset=".45" stop-color="#f0c879"/><stop offset="1" stop-color="#a4733a"/></radialGradient>
      <linearGradient id="niche" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b2815"/><stop offset="1" stop-color="#5a3d20"/></linearGradient>
      <radialGradient id="lanternGlow"><stop offset="0" stop-color="#ffd47a" stop-opacity=".55"/><stop offset="1" stop-color="#ffb347" stop-opacity="0"/></radialGradient>
      <linearGradient id="shaft" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff2c8" stop-opacity=".55"/><stop offset="1" stop-color="#fff2c8" stop-opacity="0"/></linearGradient>
      <linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a1712"/><stop offset="1" stop-color="#1c0b08"/></linearGradient>
      <linearGradient id="goldRing" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f6dc9a"/><stop offset="1" stop-color="#9c7432"/></linearGradient>
      <pattern id="lattice" width="36" height="36" patternUnits="userSpaceOnUse">
        <path d="M18 0 L36 18 L18 36 L0 18 Z" fill="none" stroke="#c99a52" stroke-width="2" opacity=".55"/>
        <circle cx="18" cy="18" r="3" fill="#e3b867" opacity=".6"/>
      </pattern>
      <pattern id="carpet" width="80" height="40" patternUnits="userSpaceOnUse">
        <rect width="80" height="40" fill="#7d2418"/>
        <path d="M0 20 L20 4 L40 20 L20 36 Z M40 20 L60 4 L80 20 L60 36 Z" fill="#9a3a22"/>
        <path d="M20 12 L28 20 L20 28 L12 20 Z M60 12 L68 20 L60 28 L52 20 Z" fill="#d9a44e"/>
      </pattern>
      <pattern id="band" width="60" height="30" patternUnits="userSpaceOnUse">
        <rect width="60" height="30" fill="#5b3a1c"/>
        <path d="M0 15 L15 3 L30 15 L15 27 Z M30 15 L45 3 L60 15 L45 27 Z" fill="none" stroke="#d9b26a" stroke-width="2"/>
      </pattern>
      <pattern id="cushion" width="120" height="70" patternUnits="userSpaceOnUse">
        <rect width="120" height="70" fill="#6e2c17"/>
        <path d="M0 35 L30 8 L60 35 L30 62 Z M60 35 L90 8 L120 35 L90 62 Z" fill="#8f4420" stroke="#e0b468" stroke-width="2"/>
        <circle cx="30" cy="35" r="5" fill="#1f5c4a"/><circle cx="90" cy="35" r="5" fill="#1f5c4a"/>
      </pattern>
    </defs>

    <!-- back wall -->
    <rect width="1920" height="660" fill="url(#wall)"/>
    <rect y="0" width="1920" height="34" fill="url(#band)"/>
    <!-- side arches (mashrabiya niches) -->
    ${arch(460, 360, 150, 600, "url(#niche)")}
    ${arch(460, 360, 150, 600, "url(#lattice)")}
    ${arch(1460, 360, 150, 600, "url(#niche)")}
    ${arch(1460, 360, 150, 600, "url(#lattice)")}
    <!-- central arch of light -->
    ${arch(960, 440, 60, 640, "#6b4a26")}
    ${arch(960, 400, 84, 640, "url(#centerGlow)")}
    ${arch(960, 400, 84, 640, "url(#lattice)", 'opacity=".35"')}
    <path d="M900,110 L1020,110 L1180,660 L740,660 Z" fill="url(#shaft)"/>
    <!-- columns -->
    ${[700, 1220, 210, 1710].map((x) => `<rect x="${x - 18}" y="120" width="36" height="540" fill="#6b4a26"/><rect x="${x - 26}" y="110" width="52" height="22" fill="#d9b26a"/><rect x="${x - 26}" y="640" width="52" height="20" fill="#d9b26a"/>`).join("")}
    <!-- lanterns -->
    ${lantern(460, 230, "a")}${lantern(1460, 230, "b")}${lantern(960, 70, "c")}
    <!-- back cushions along the wall -->
    <rect x="150" y="520" width="680" height="120" rx="18" fill="url(#cushion)"/>
    <rect x="1090" y="520" width="680" height="120" rx="18" fill="url(#cushion)"/>
    <rect x="150" y="520" width="680" height="10" rx="5" fill="#e0b468" opacity=".7"/>
    <rect x="1090" y="520" width="680" height="10" rx="5" fill="#e0b468" opacity=".7"/>
    <!-- floor + carpets -->
    <rect y="640" width="1920" height="440" fill="url(#floor)"/>
    <path d="M110,650 L1810,650 L1920,1080 L0,1080 Z" fill="url(#carpet)"/>
    <path d="M110,650 L1810,650 L1920,1080 L0,1080 Z" fill="none" stroke="#d9a44e" stroke-width="10"/>
    <path d="M860,650 L1060,650 L1180,1080 L740,1080 Z" fill="#c9a46a" opacity=".55"/>
    <path d="M860,650 L1060,650 L1180,1080 L740,1080 Z" fill="none" stroke="#f0d08a" stroke-width="4" opacity=".7"/>
    ${motes}

    <style>.nameplate{font:600 24px ${getComputedStyle(document.body).fontFamily};fill:#f3dfb2;opacity:.0}</style>

    <!-- sheikhs (screen right → left: Ibrahim, Mohamedou, Mohamed al-Hafiz, Khalil) -->
    ${cast.seating_order_screen_right_to_left.map((id) => seatedSheikh(byId[id])).join("")}
    <!-- Mohamed al-Mushri standing in the central aisle -->
    ${standingMushri(byId.mohamed_mushri)}

    <!-- warm vignette -->
    <radialGradient id="vig" cx=".5" cy=".5" r=".75"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".55"/></radialGradient>
    <rect width="1920" height="1080" fill="url(#vig)"/>
  </svg>`;

  /* ——— UI: scene bar + shot list ——— */
  const sceneBar = $("sceneBar");
  sceneBar.innerHTML = shotsDoc.scenes.map((s) =>
    `<div class="seg" style="left:${(s.start / DUR) * 100}%;width:${((s.end - s.start) / DUR) * 100}%">${s.n}. ${esc(s.name)}</div>`
  ).join("") + `<div class="head" id="playhead"></div>`;

  const subjectName = (s) => (byId[s] ? byId[s].name : s);
  $("shots").innerHTML = SHOTS.map((s) =>
    `<li data-t="${s.start}" id="li-${s.id}"><span class="id">${s.id}</span><span class="tm">${fmt(s.start)}–${fmt(s.end)}</span><span class="sz">${esc(s.size)}</span><span>${esc(subjectName(s.subject))}${s.verse ? ` · البيت ${s.verse}` : ""} — ${esc(s.desc)}</span></li>`
  ).join("");
  $("shots").addEventListener("click", (e) => { const li = e.target.closest("li"); if (li) seek(+li.dataset.t + 0.01); });
  sceneBar.addEventListener("click", (e) => { const r = sceneBar.getBoundingClientRect(); seek(((e.clientX - r.left) / r.width) * DUR); });

  /* ——— clock & audio ———
   * The audio file spans the whole film (silence, then the recitation at audio_offset, then
   * silence), so while playing the audio element IS the clock: it is started inside the user's
   * tap (required on phones) and never re-seeked or restarted by the animation loop. */
  const audio = $("audio");
  let t = 0, playing = false, last = 0, actx, analyser, buf, audioOK = true;
  const TOUCH = matchMedia("(pointer: coarse)").matches;

  function ensureAnalyser() {
    // the voice-level meter routes audio through Web Audio; phones can mute or delay that path
    if (actx || TOUCH) return;
    try {
      actx = new AudioContext();
      const src = actx.createMediaElementSource(audio);
      analyser = actx.createAnalyser(); analyser.fftSize = 1024; buf = new Uint8Array(analyser.fftSize);
      src.connect(analyser); analyser.connect(actx.destination);
    } catch (e) { console.warn("analyser unavailable", e); }
  }
  function level() {
    if (!analyser || audio.paused) return 0;
    analyser.getByteTimeDomainData(buf);
    let s = 0; for (const v of buf) { const d = (v - 128) / 128; s += d * d; }
    return Math.sqrt(s / buf.length);
  }
  function setPlaying(p) {
    playing = p;
    ensureAnalyser(); if (actx && actx.state === "suspended") actx.resume();
    if (p) {
      audioOK = true;
      if (Math.abs(audio.currentTime - t) > 0.05) audio.currentTime = t;
      const pr = audio.play();                       // called synchronously inside the tap
      if (pr) pr.catch((err) => { console.warn("audio blocked", err); audioOK = false; });
    } else audio.pause();
    $("playBtn").textContent = p ? "❚❚ إيقاف مؤقت" : "▶ تشغيل";
    $("bigPlay").hidden = p;
    last = performance.now();
  }
  function seek(v) {
    $("bigPlay").hidden = true; t = clamp(v, 0, DUR);
    audio.currentTime = t;                           // one seek per user action, never from the loop
    render();
  }
  audio.addEventListener("ended", () => { t = DUR; setPlaying(false); render(); });

  $("playBtn").onclick = $("bigPlay").onclick = () => { if (t >= DUR) t = 0; setPlaying(!playing); };
  $("restartBtn").onclick = () => { seek(0); setPlaying(true); };
  $("scrub").max = DUR;
  $("scrub").oninput = (e) => seek(+e.target.value);
  document.querySelectorAll('input[name=ratio]').forEach((r) => r.onchange = () => {
    $("viewport").className = "viewport ratio-" + r.value; render();
  });
  $("subsToggle").onchange = render; $("hudToggle").onchange = render;
  document.addEventListener("keydown", (e) => { if (e.code === "Space" && e.target.tagName !== "INPUT") { e.preventDefault(); $("playBtn").click(); } });

  /* ——— render ——— */
  const stage = $("stage"), vp = $("viewport");
  let activeShot = null;

  // photoreal renders (tools/composite) replace the drawing for these shots; others keep the SVG
  const R = "../renders/";
  const PLATE_FILES = {
    mushri: "closeup_S05_mohamed_mushri.jpg", ibrahim: "closeup_S07_ibrahim_niass.jpg",
    mohamedou: "closeup_S09_mohamedou_nahwi.jpg", hafiz: "closeup_S11_mohamed_hafiz_nahwi.jpg",
    khalil: "closeup_S13_khalil_nahwi.jpg", group: "hero_S15.jpg",
  };
  const PLATE_FOR = { S05: "mushri", S08: "mushri", S10: "mushri", S12: "mushri", S07: "ibrahim",
    S09: "mohamedou", S11: "hafiz", S13: "khalil", S15: "group", S16: "group", S17: "group" };
  const plates = {};
  for (const [k, f] of Object.entries(PLATE_FILES)) {
    const img = new Image(); img.src = R + f; img.alt = ""; img.decoding = "async";
    $("plates").appendChild(img); plates[k] = img;
  }

  function shotAt(time) { return SHOTS.find((s) => time >= s.start && time < s.end) || SHOTS[SHOTS.length - 1]; }

  function render() {
    const s = shotAt(t), k = clamp((t - s.start) / (s.end - s.start), 0, 1);
    const e = (ease[s.ease] || ease.smooth)(k);
    let [cx, cy, fh] = s.cam[0].map((v, i) => lerp(v, s.cam[1][i], e));
    const vw = vp.clientWidth, vh = vp.clientHeight;
    fh = Math.min(fh, 1080);
    let sc = vh / fh;
    const visW = vw / sc;
    if (visW > 1920) sc = vw / 1920;
    const halfW = vw / sc / 2, halfH = vh / sc / 2;
    cx = clamp(cx, halfW, 1920 - halfW); cy = clamp(cy, halfH, 1080 - halfH);
    stage.style.transform = `translate(${vw / 2 - cx * sc}px, ${vh / 2 - cy * sc}px) scale(${sc})`;

    // photoreal plate with a slow push-in across the shot
    const pk = PLATE_FOR[s.id];
    for (const [k, img] of Object.entries(plates)) {
      const on = k === pk && img.complete && img.naturalWidth > 0;
      img.classList.toggle("on", on);
      if (on) img.style.transform = `scale(${(1 + 0.045 * e).toFixed(4)})`;
    }

    // fades, dim, titles
    let fade = 0;
    if (s.fade_in && t - s.start < s.fade_in) fade = 1 - (t - s.start) / s.fade_in;
    if (s.fade_out && s.end - t < s.fade_out) fade = 1 - (s.end - t) / s.fade_out;
    $("fade").style.opacity = t >= DUR ? 1 : fade;
    const titleStart = SHOTS.find((x) => x.overlay === "main").start, tagStart = SHOTS.find((x) => x.overlay === "tagline").start;
    const ramp = (from, len = 1.4) => clamp((t - from) / len, 0, 1);
    $("dim").style.opacity = t >= titleStart ? ramp(titleStart, 1.6) : 0;
    $("titleMain").textContent = shotsDoc.titles.main;
    $("titleTag").textContent = shotsDoc.titles.tagline;
    $("titleMain").style.opacity = ramp(titleStart + 0.4);
    $("titleTag").style.opacity = ramp(tagStart + 0.2);

    // subtitles (verses)
    const at = t - OFF, v = poem.verses.find((x) => at >= x.start - 0.15 && at <= x.end + 0.35);
    const subs = $("subs");
    if (v && $("subsToggle").checked) {
      subs.innerHTML = `<span class="line">${esc(v.sadr)}</span><span class="sep">⁂</span><span class="line">${esc(v.ajuz)}</span>`;
      subs.style.opacity = 1;
    } else subs.style.opacity = 0;

    // focus on the sheikh in shot
    document.querySelectorAll(".char.focus").forEach((n) => n.classList.remove("focus"));
    const focusEl = document.getElementById("char-" + s.subject); if (focusEl) focusEl.classList.add("focus");

    // speaking ring follows the real voice level while Mushri is on screen
    const ring = document.getElementById("speakRing");
    if (ring) ring.setAttribute("opacity", Math.min(1, level() * 9).toFixed(2));

    // HUD
    const hud = $("hud");
    hud.style.display = $("hudToggle").checked ? "" : "none";
    const sc3 = shotsDoc.scenes.find((x) => x.n === s.scene);
    hud.innerHTML = `<b>${s.id}</b> · المشهد ${s.scene}: ${esc(sc3.name)} · ${esc(s.size)}<br>${esc(subjectName(s.subject))}${s.verse ? ` · البيت ${s.verse}` : ""}${s.lipsync ? " · مزامنة شفاه" : ""}${s.no_depiction ? " · بلا تجسيد" : ""}<div class="meta">cam (${cx.toFixed(0)}, ${cy.toFixed(0)}) · frame h ${fh.toFixed(0)} · t ${t.toFixed(2)}s${at >= 0 && at <= poem.audio.duration_sec ? ` · audio ${at.toFixed(2)}s` : ""}</div>`;

    // timeline UI
    $("scrub").value = t;
    $("clock").textContent = `${fmt(t)} / ${fmt(DUR)}`;
    $("playhead").style.left = (t / DUR) * 100 + "%";
    if (activeShot !== s.id) {
      document.querySelectorAll("#shots li.active").forEach((n) => n.classList.remove("active"));
      $("li-" + s.id).classList.add("active"); activeShot = s.id;
    }
  }

  function frame(now) {
    if (playing) {
      // audio is the master clock; while it is still buffering (paused-by-browser / waiting) the
      // picture waits for it instead of running ahead. Without usable audio, fall back to the timer.
      const audioClock = audioOK && !audio.error;
      if (audioClock) t = audio.currentTime;
      else t += (now - last) / 1000;
      // the film ends on the outro voice's last sample: with audio as the clock, stop on its
      // "ended" event (never pause it early); the timer fallback stops at DUR
      if (t >= DUR) { t = DUR; if (!audioClock || audio.ended) setPlaying(false); }
    }
    last = now;
    render();
    requestAnimationFrame(frame);
  }
  window.addEventListener("resize", render);
  window.__previz = { seek, get t() { return t; }, shots: SHOTS };
  requestAnimationFrame(frame);
})();
