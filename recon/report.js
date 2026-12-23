(() => {
  const $ = (s, el = document) => el.querySelector(s), all = (s, el = document) => [...el.querySelectorAll(s)];
  const calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const data = JSON.parse($("#dots").textContent), N = data.sizes.reduce((a, b) => a + b, 0), ALL = N + data.extra.length;
  const root = document.documentElement, stage = $(".stage"), canvas = $("canvas"), pen = canvas.getContext("2d"), tip = $(".tip");
  const tabs = all(".loads a"), stories = all(".steps"), scenes = all(".scenes"), sheets = all(".records"), track = all(".track li");
  const LAST = track.length - 1, colour = ["#d1432b", "#7a4fd0", "#b97500", "#1b7fa8"];
  root.classList.add("js");
  stories.forEach(el => { for (let k = 0; k < 5; k++) { const stop = document.createElement("i"); stop.className = "stop"; stop.style.top = k * 20 + "%"; el.append(stop); } });

  // Each dot either glides from a to b, or fades out at a and in at b. Nothing hops, and at rest nothing moves.
  const F = () => new Float64Array(ALL);
  const ax = F(), ay = F(), ar = F(), bx = F(), by = F(), br = F(), x = F(), y = F(), r = F(), t0 = F(), ms = F().fill(1), fades = new Uint8Array(ALL), turnAt = F().fill(Infinity);
  const block = [], place = [];                             // company block of each dot, and its seat in it
  data.sizes.forEach((n, k) => { for (let s = 0; s < n; s++) { block.push(k); place.push(s); } });
  const room = [...data.sizes];
  data.extra.forEach(k => { block.push(k); place.push(room[k]++); });

  const lost = id => !!id && id.startsWith("I01");           // it never left the old system
  let W = 0, H = 0, load = -1, step = -1, turn = 0, wrong = new Map(), counting = false;
  const ease = t => t < .5 ? 4 * t * t * t : 1 - (2 - 2 * t) ** 3 / 2;
  let until = 0, ghost = 0;                                  // when the last dot is at rest; how visible the copies in the old system are

  function send(i, tx, ty, tr, delay = 0, time = 800, fade = false) {
    ax[i] = x[i]; ay[i] = y[i]; ar[i] = r[i]; bx[i] = tx; by[i] = ty; br[i] = tr;
    if (fade && r[i] < .05) { ax[i] = tx; ay[i] = ty; fade = false; }
    t0[i] = performance.now() + (calm ? -1e5 : delay); ms[i] = time; fades[i] = fade;
    turnAt[i] = !wrong.has(i) || step === 0 ? Infinity : Math.min(turnAt[i], t0[i] + time * .6);
    until = Math.max(until, t0[i] + time); wake();
  }
  // Measured inside the stage, so scrolling does not matter.
  const boxOf = el => {
    let u = 0, v = 0;
    for (let p = el; p && p !== stage; p = p.offsetParent) { u += p.offsetLeft; v += p.offsetTop; }
    return { x: u, y: v, w: el.offsetWidth, h: el.offsetHeight };
  };
  function grid(box, n, most = 99, top = false) {
    let s = Math.min(most, Math.sqrt(box.w * box.h / Math.max(1, n)));
    while (s > .5 && Math.floor(box.w / s) * Math.floor(box.h / s) < n) s *= .985;
    const cols = Math.max(1, Math.floor(box.w / s)), high = Math.ceil(n / cols) * s;
    return { s, at: i => [box.x + (i % cols + .5) * s, box.y + (top ? 0 : (box.h - high) / 2) + (Math.floor(i / cols) + .5) * s] };
  }
  const here = s => $(s, scenes[load]);
  const seats = side => {
    const boxes = all(`.${side} li i`, scenes[load]).map(boxOf);
    const s = Math.min(...boxes.map((b, k) => grid(b, room[k]).s));     // one dot size for all companies
    return boxes.map((b, k) => grid(b, room[k], s, true));
  };
  const seat = (g, i) => g[block[i]].at(place[i]);

  function letters(word) {
    const b = boxOf(here(".word")), c = document.createElement("canvas"), p = c.getContext("2d", { willReadFrequently: true });
    c.width = Math.max(1, Math.round(b.w)); c.height = Math.max(1, Math.round(b.h));
    p.font = "500 100px News, serif";
    const m = p.measureText(word), size = 100 * Math.min(b.w * .96 / m.width, b.h * .96 / (m.actualBoundingBoxAscent + m.actualBoundingBoxDescent));
    p.font = `500 ${size}px News, serif`; p.textAlign = "center"; p.lineWidth = size * .022; p.lineJoin = "round";
    const at = (b.h + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) * size / 100) / 2;
    p.fillText(word, b.w / 2, at); p.strokeText(word, b.w / 2, at);
    const px = p.getImageData(0, 0, c.width, c.height).data;
    const pick = s => {
      const out = [];
      for (let u = s / 2; u < c.width; u += s) for (let v = s / 2; v < c.height; v += s)
        if (px[(Math.floor(v) * c.width + Math.floor(u)) * 4 + 3] > 110) out.push([b.x + u, b.y + v]);
      return out;
    };
    let low = 1.2, high = 40;
    for (let k = 0; k < 14; k++) { const s = (low + high) / 2; pick(s).length > ALL ? low = s : high = s; }
    return { s: high, points: pick(high) };
  }

  // ---- the scenes
  function gather(mine, from) {                              // everything in the old system
    const g = seats("old");
    for (let i = 0; i < ALL; i++) {
      const [u, v] = seat(g, i), size = i < N ? g[0].s * .3 : 0;
      if (from < 0) { x[i] = u; y[i] = v; r[i] = 0; }
      send(i, u, v, size, from < 0 ? (u - g[0].at(0)[0]) / W * 900 : 0, from < 0 ? 500 : 700, from > 1 || i >= N);
    }
  }
  function cross(mine, from) {                               // one straight glide, the nearest column first
    const a = seats("old"), b = seats("new"), wide = boxOf(here(".old")).w;
    counting = from < 1 || from === 9;
    for (let i = 0; i < ALL; i++) {
      const id = wrong.get(i), [u, v] = seat(lost(id) ? a : b, i), size = b[0].s * (id ? .42 : .3);
      if (i >= N && !id) { send(i, u, v, 0, 0, 200, true); continue; }
      if (!counting) { send(i, u, v, size, 0, 700, !id); continue; }
      const [p, q] = seat(a, i);
      if (i >= N) { x[i] = u; y[i] = v; r[i] = 0; send(i, u, v, size, 1900, 500); continue; }     // it never left: it just appears
      x[i] = p; y[i] = q; r[i] = a[0].s * .3; turnAt[i] = Infinity;
      send(i, u, v, size, lost(id) ? 1500 : 150 + (1 - (p - a[0].at(0)[0]) / wide) * 900, lost(id) ? 500 : 1000);
    }
  }
  function sameStrip() {
    const free = [];
    for (let i = 0; i < ALL; i++) if (!wrong.has(i)) i < N ? free.push(i) : send(i, x[i], y[i], 0, 0, 200);
    const g = grid(boxOf(here(".same i")), free.length, 7);
    free.forEach((i, k) => { const [u, v] = g.at(k); send(i, u, v, g.s * .3, 0, 700, true); });
  }
  const lineUp = (el, dots, start, most, fade) => {                // each cause a moment after the one before
    if (!el || !dots.length) return start;
    const own = boxOf(el), g = grid(own.w ? own : boxOf(here(".same i")), dots.length, most);   // no room for them on a small phone
    dots.forEach((i, k) => { const [u, v] = g.at(k); send(i, u, v, g.s * .36, start, fade ? 600 : 900, fade); });
    return start + (fade ? 0 : 60);
  };
  const mineOf = row => row.dots.map(d => d[0]).filter(i => wrong.get(i) === row.id);
  const play = [
    gather,
    cross,
    (mine, from) => {                                        // sorting is the one time the wrong ones travel
      sameStrip();
      let start = 100;
      data.loads[load].rows.forEach(row => { start = lineUp($(`[data-rule="${row.id}"] i`, here(".differences")), mineOf(row), start, 13, from !== 1); });
    },
    () => {                                                  // the wrong ones stand next to their cause, the rest step back
      for (let i = 0; i < ALL; i++) if (!wrong.has(i)) send(i, x[i], y[i], 0, 0, 300);
      let start = 100;
      data.loads[load].rows.forEach(row => { start = lineUp($(`[data-rule="${row.id}"] i`, here(".money")), mineOf(row), start, 8, true); });
    },
    () => {                                                  // the word appears from left to right
      const w = letters(data.loads[load].word), bad = [...wrong.keys()], every = Math.max(1, Math.floor(ALL / Math.max(1, bad.length)));
      const good = [...Array(ALL).keys()].filter(i => !wrong.has(i)); let g = 0, b = 0;
      for (let k = 0; k < ALL; k++) {
        const i = (k % every === 0 && b < bad.length) || g >= good.length ? bad[b++] : good[g++], [u, v] = w.points[Math.floor(k * w.points.length / ALL)];
        send(i, u, v, w.s * (wrong.has(i) ? .47 : .38), k / ALL * 500, 600, true);
      }
    },
  ];

  function show(to, which = load, again = false) {
    if (W && !stage.clientWidth) return;                     // hidden while printing
    const at = Math.min(to, 4), changed = which !== load, from = changed && load >= 0 ? 9 : step;
    track.forEach((li, i) => { li.classList.toggle("done", i < to); li.classList.toggle("here", i === to);
      i === to ? li.firstElementChild.setAttribute("aria-current", "step") : li.firstElementChild.removeAttribute("aria-current"); });
    $(".back").disabled = to === 0; $(".fore").disabled = to === LAST;
    if (at === step && !changed && !again) return;
    step = at; turn++; counting = false; hush();
    if (changed) {
      load = which; wrong = new Map();
      data.loads[load].rows.forEach(row => row.dots.forEach(d => wrong.has(d[0]) || wrong.set(d[0], row.id)));
      for (const set of [stories, scenes, sheets]) set.forEach((el, i) => el.classList.toggle("on", i === load));
      tabs.forEach((t, i) => i === load ? t.setAttribute("aria-current", "page") : t.removeAttribute("aria-current"));
      root.classList.remove("mid", "go", "start"); root.classList.add(scenes[load].classList[1]);
    }
    stage.className = "stage at-" + step; until = performance.now();
    stories.forEach(el => all("section", el).forEach((s, i) => { s.classList.toggle("now", i === step); }));
    if (!counting) all(".new .n", scenes[load]).forEach((el, k) => el.textContent = (k ? data.loads[load].arrive[k - 1] : data.loads[load].arrive.reduce((a, b) => a + b)).toLocaleString("en-US"));
    if (!W) return;
    play[step](turn, from);
  }

  // ---- drawing
  const kindOf = id => data.loads[load].rows.find(q => q.id === id).kind;
  function draw(now) {
    pen.clearRect(0, 0, W, H);
    const landed = data.sizes.map(() => 0); let late = 0;
    const groups = [new Path2D(), new Path2D(), new Path2D(), new Path2D(), new Path2D()];
    for (let i = 0; i < ALL; i++) {
      const t = Math.min(1, Math.max(0, (now - t0[i]) / ms[i])), e = ease(t);
      if (fades[i]) { const late = t >= .5; x[i] = late ? bx[i] : ax[i]; y[i] = late ? by[i] : ay[i]; r[i] = late ? br[i] * (2 * t - 1) : ar[i] * (1 - 2 * t); }
      else { x[i] = ax[i] + (bx[i] - ax[i]) * e; y[i] = ay[i] + (by[i] - ay[i]) * e; r[i] = ar[i] + (br[i] - ar[i]) * e; }
      if (counting && !lost(wrong.get(i)) && br[i] > 0) t >= .9 ? landed[block[i]]++ : late++;
      if (r[i] < .05) continue;
      const g = groups[now >= turnAt[i] ? 1 + kindOf(wrong.get(i)) : 0];
      g.moveTo(x[i] + r[i], y[i]); g.arc(x[i], y[i], r[i], 0, 6.2832);
    }
    ghost += ((step === 1 ? 1 : 0) - ghost) * (calm ? 1 : .14);
    if (ghost > .01) {                                       // a load copies: the old system keeps a pale dot
      const g = new Path2D(), a = seats("old"), size = a[0].s * .3;
      for (let i = 0; i < N; i++) { const [u, v] = seat(a, i); g.moveTo(u + size, v); g.arc(u, v, size, 0, 6.2832); }
      pen.globalCompositeOperation = "destination-over"; pen.globalAlpha = .2 * ghost; pen.fillStyle = "#34466f"; pen.fill(g);
      pen.globalAlpha = 1; pen.globalCompositeOperation = "source-over";
    }
    groups.forEach((g, k) => { pen.fillStyle = k ? colour[k - 1] : "#34466f"; pen.fill(g); });
    if (counting) {                                          // the counters follow the dots that have landed
      const done = !late, goal = data.loads[load].arrive;
      const out = goal.map((n, k) => done ? n : Math.min(n, Math.round(landed[k] * data.leave[k] / data.sizes[k])));
      all(".new .n", scenes[load]).forEach((el, k) => el.textContent = (k ? out[k - 1] : out.reduce((a, b) => a + b)).toLocaleString("en-US"));
      if (done) counting = false;
    }
  }
  let frame = 0;
  const loop = now => { draw(now); frame = now < until + 700 || counting ? requestAnimationFrame(loop) : 0; };     // rests when the dots rest
  function wake() { if (!frame) frame = requestAnimationFrame(loop); }

  // ---- one gesture, one step
  const topOf = k => k === LAST ? sheets[load].getBoundingClientRect().top + scrollY : k * (stories[load].firstElementChild.offsetHeight);
  const go = (k, how = "smooth") => {
    k = Math.max(0, Math.min(LAST, k));
    scrollTo({ top: topOf(k), behavior: calm || k < LAST && scrollY < topOf(LAST - 1) + 2 ? "instant" : how });
  };
  const where = () => scrollY > topOf(LAST) - innerHeight * .5 ? LAST : Math.max(0, Math.min(4, Math.round(scrollY / topOf(1))));
  let aim = 0, busy = 0, before = 0, force = 0;
  const move = d => { aim = Math.max(0, Math.min(LAST, (performance.now() < busy ? aim : where()) + d)); busy = performance.now() + 650; go(aim); };
  addEventListener("scroll", () => show(performance.now() < busy ? aim : where()), { passive: true });
  addEventListener("wheel", e => {
    if (e.ctrlKey || Math.abs(e.deltaY) < 2) return;
    const end = topOf(LAST), free = e.deltaY > 0 ? scrollY >= end - 2 : scrollY > end + 2;
    if (free && performance.now() > busy) return;
    e.preventDefault();
    const now = performance.now(), size = Math.abs(e.deltaY), tail = now - before < 90 && size <= force;
    before = now; force = size;
    if (now > busy && !tail) move(Math.sign(e.deltaY));
  }, { passive: false });
  addEventListener("scrollend", () => { if (matchMedia("(pointer:fine)").matches && performance.now() > busy && scrollY < topOf(LAST) - 2 && Math.abs(scrollY - topOf(where())) > 3) go(where()); });
  addEventListener("keydown", e => {
    if (e.target.closest("input,summary,.scroll") || e.altKey || e.ctrlKey || e.metaKey || e.key === " " && e.target.closest("button,a")) return;
    const d = { ArrowRight: 1, ArrowDown: 1, PageDown: 1, " ": e.shiftKey ? -1 : 1, ArrowLeft: -1, ArrowUp: -1, PageUp: -1 }[e.key];
    if (!d || where() === LAST && !e.key.match(/Left|Right/) && (d > 0 || scrollY > topOf(LAST) + 2)) return;
    e.preventDefault(); move(d);
  });
  const jump = k => { aim = k; busy = performance.now() + 700; go(k); };
  track.forEach((li, k) => li.firstElementChild.addEventListener("click", () => jump(k)));
  $(".back").addEventListener("click", () => move(-1)); $(".fore").addEventListener("click", () => move(1));

  // ---- the records: a list on the left, one check on the right
  const pick = (link, look = false) => {
    const sheet = link.closest(".records");
    all(".index a", sheet).forEach(a => a === link ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
    all("article", sheet).forEach(a => a.classList.toggle("on", "#" + a.id === link.hash));
    const top = $(link.hash).getBoundingClientRect().top;
    if (look && (innerWidth <= 860 || top < 70)) scrollBy({ top: top - 90, behavior: calm ? "instant" : "smooth" });
  };
  sheets.forEach(sheet => {
    const links = all(".index a", sheet), input = $("input", sheet);
    const nothing = $(".nothing", sheet), title = tabs.length ? $("b", tabs[sheets.indexOf(sheet)]).textContent.toLowerCase() : "this load";
    links.forEach(a => { a.dataset.n = a.lastElementChild.textContent; a.addEventListener("click", e => { e.preventDefault(); pick(a, true); }); });
    pick(links[0]);
    const search = () => {
      const q = input.value.trim().toLowerCase(); let first;
      links.forEach(a => {
        const page = $(a.hash), rows = all("tbody tr", page); let n = 0;
        if (a.matches(".meta")) { a.hidden = !!q; return; }
        rows.forEach(tr => { tr.hidden = !!q && !tr.textContent.toLowerCase().includes(q); n += !tr.hidden; });
        a.hidden = !n; a.lastElementChild.textContent = q ? n : a.dataset.n; if (n && !first) first = a;
        $(".hit", page)?.remove();
        if (q && n) { const hit = document.createElement("span"); hit.className = "hit"; hit.textContent = ` Showing ${n} of ${rows.length}.`; $("header p", page).append(hit); }
      });
      all("h4", sheet).forEach(h => { let el = h.nextElementSibling, some = false; while (el?.matches("a")) { some ||= !el.hidden; el = el.nextElementSibling; } h.hidden = !some; });
      if (!q) pick(links[0]); else if (first && $(".index [aria-current]", sheet).hidden) pick(first);
      $(".desk", sheet).hidden = !!q && !first; nothing.hidden = !q || !!first;
      if (!nothing.hidden) {
        const clear = document.createElement("button"); clear.type = "button"; clear.textContent = "Clear the search";
        clear.addEventListener("click", () => { input.value = ""; search(); input.focus(); });
        nothing.replaceChildren(`No finding for \u201c${input.value.trim()}\u201d in ${title}.`, clear);
      }
    };
    input.addEventListener("input", search);
    $(".print", sheet).addEventListener("click", () => print());
  });
  all(".differences button").forEach(b => b.addEventListener("click", () => {
    pick($(`.index a[href$="-${b.dataset.go}"]`, sheets[load])); jump(LAST);
  }));

  // ---- what the pointer finds
  const say = (e, title, body) => {
    tip.replaceChildren(); if (title) { const b = document.createElement("b"); b.textContent = title; tip.append(b); } tip.append(body);
    tip.style.transform = `translate(${Math.max(8, Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 10))}px,${e.clientY > innerHeight / 2 ? e.clientY - tip.offsetHeight - 14 : e.clientY + 18}px)`;
    tip.style.opacity = 1;
  };
  function hush() { tip.style.opacity = 0; }
  stage.addEventListener("pointermove", e => {
    if (e.pointerType === "touch") return;
    const b = stage.getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top; let best = 9, hit = -1;
    for (const i of wrong.keys()) { const d = Math.hypot(x[i] - px, y[i] - py); if (d < best && r[i] > .1 && turnAt[i] < performance.now()) { best = d; hit = i; } }
    if (hit >= 0) {
      const id = wrong.get(hit), d = data.loads[load].rows.find(q => q.id === id).dots.find(q => q[0] === hit);
      return say(e, $(`[data-rule="${id}"] span`, here(".differences")).textContent, `${d[1]}: ${d[2]} \u2192 ${d[3]}`);
    }
    const row = e.target.closest?.("[data-tip]");
    row ? say(e, "", row.dataset.tip) : hush();
  });
  stage.addEventListener("pointerleave", hush);

  all(".loads a, a.next[href^='#load']").forEach(a => a.addEventListener("click", e => {
    e.preventDefault(); history.replaceState(null, "", a.hash); const k = where(); show(k, +a.hash.slice(6));
    if (k === LAST) go(LAST, "instant");
  }));
  all(".steps a[href$='-sheet']").forEach(a => a.addEventListener("click", e => { e.preventDefault(); pick($(`.index a[href="${a.hash}"]`, sheets[load])); jump(LAST); }));
  all("a.next[href='#step-1']").forEach(a => a.addEventListener("click", e => { e.preventDefault(); jump(1); }));

  const size = () => {
    const w = stage.clientWidth, h = stage.clientHeight, k = Math.min(2, devicePixelRatio || 1);
    if (!w || w === W && h === H) return;                    // no width: the page is being printed
    const first = !W; W = w; H = h;
    canvas.width = W * k; canvas.height = H * k; pen.setTransform(k, 0, 0, k, 0, 0);
    if (!first) { if (scrollY < topOf(LAST) - 2) go(step, "instant"); show(where(), load, true); }
  };
  addEventListener("afterprint", () => show(where(), load, true));
  const begin = () => {
    size();
    for (let i = 0; i < ALL; i++) { r[i] = 0; }
    const m = /^#load-(\d+)$/.exec(location.hash), l = m && stories[+m[1]] ? +m[1] : 0;
    stories[l].classList.add("on"); sheets[l].classList.add("on"); load = -1;
    const top = scrollY, h = innerHeight; show(Math.min(4, Math.round(top / h)), l);
    new ResizeObserver(size).observe(stage);
  };
  Promise.all(["500 100px News", "400 16px Hanken"].map(f => document.fonts.load(f))).then(begin, begin);
})();
