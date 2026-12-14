// Holiday effects for chat.py: WebGPU sky, snow and confetti, plus DOM decorations.
// Presentation only. It watches the chat DOM and never touches the bot.
const SNOW = 40000, BURST = 6000, STRIDE = 8; // floats per particle
const MODES = ["unhinged", "cozy", "still"];
const LABELS = { unhinged: "🤪 Unhinged", cozy: "☕ Cozy", still: "⏸ Still" };
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

let mode = reduced ? "still" : localStorage.getItem("fx-mode") || "unhinged";
let storm = 0, thinking = false, toolCount = 0;
let burst = () => {}, redraw = () => {};
const mouse = [-9999, -9999];

const COMMON = /* wgsl */ `
struct U { res: vec2f, mouse: vec2f, time: f32, dt: f32, storm: f32, wild: f32 }
struct P { pos: vec2f, vel: vec2f, life: f32, kind: f32, size: f32, seed: f32 }
@group(0) @binding(0) var<uniform> u: U;
fn hash(p: vec2f) -> f32 { return fract(sin(dot(p, vec2f(127.1, 311.7))) * 43758.5453); }
fn noise(p: vec2f) -> f32 {
  let i = floor(p); let f = fract(p); let s = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2f(1, 0)), s.x), mix(hash(i + vec2f(0, 1)), hash(i + vec2f(1, 1)), s.x), s.y);
}
`;

const SIM = COMMON + /* wgsl */ `
@group(0) @binding(1) var<storage, read_write> ps: array<P>;
@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) id: vec3u) {
  let i = id.x;
  if (i >= arrayLength(&ps)) { return; }
  var p = ps[i];
  let away = p.pos - u.mouse;
  let gust = normalize(away + vec2f(0.001)) * max(0.0, 1.0 - length(away) / (140.0 + 80.0 * u.wild));
  if (i < ${SNOW}u) {
    let swirl = noise(p.pos * 0.004 + vec2f(u.time * 0.15, p.seed)) - 0.5;
    let target_v = vec2f(swirl * (90.0 + 120.0 * u.wild) + u.storm * 520.0,
                         (18.0 + p.size * 14.0) * (1.0 + u.storm * 2.5 + u.wild * 0.6));
    p.vel = mix(p.vel, target_v, min(1.0, u.dt * 2.0)) + gust * 2200.0 * u.dt;
    p.pos += p.vel * u.dt;
    p.pos = p.pos - floor(p.pos / u.res) * u.res;
  } else if (p.life > 0.0) {
    p.vel = p.vel * (1.0 - 1.1 * u.dt) + vec2f(0.0, 420.0 * u.dt) + gust * 1400.0 * u.dt;
    p.pos += p.vel * u.dt;
    p.life -= u.dt;
  }
  ps[i] = p;
}
`;

const SPRITES = COMMON + /* wgsl */ `
@group(0) @binding(1) var<storage, read> ps: array<P>;
struct V { @builtin(position) pos: vec4f, @location(0) uv: vec2f,
           @location(1) @interpolate(flat) kind: u32, @location(2) @interpolate(flat) seed: f32,
           @location(3) alpha: f32 }
@vertex fn vs(@builtin(vertex_index) v: u32, @builtin(instance_index) i: u32) -> V {
  let p = ps[i];
  let corner = vec2f(f32(v & 1u), f32(v >> 1u)) * 2.0 - 1.0;
  let snow = i < ${SNOW}u;
  let angle = select(u.time * (p.seed - 0.5) * 8.0 + p.seed * 6.28, 0.0, snow);
  let r = mat2x2f(cos(angle), sin(angle), -sin(angle), cos(angle));
  let size = select(p.size * step(0.0, p.life), p.size, snow);
  let px = p.pos + r * corner * size;
  var o: V;
  o.pos = vec4f(px.x / u.res.x * 2.0 - 1.0, 1.0 - px.y / u.res.y * 2.0, 0.0, 1.0);
  o.uv = corner; o.kind = u32(p.kind); o.seed = p.seed;
  o.alpha = select(clamp(p.life, 0.0, 1.0), 0.35 + 0.5 * p.seed, snow);
  return o;
}
fn box(p: vec2f, b: vec2f) -> f32 { let d = abs(p) - b; return max(d.x, d.y); }
fn palette(s: f32) -> vec3f {
  var c = array<vec3f, 5>(vec3f(0.93, 0.16, 0.22), vec3f(1.0, 0.79, 0.24), vec3f(0.18, 0.83, 0.45),
                          vec3f(0.35, 0.72, 1.0), vec3f(0.96, 0.36, 0.78));
  return c[u32(s * 4.999)];
}
@fragment fn fs(o: V) -> @location(0) vec4f {
  let p = o.uv; var col = palette(o.seed); var a = 0.0;
  switch o.kind {
    case 0u: { col = vec3f(0.93, 0.97, 1.0); a = smoothstep(1.0, 0.1, length(p)); }
    case 1u: { // bauble
      a = step(length(p - vec2f(0.0, 0.1)), 0.8);
      col = col * (1.0 - 0.35 * length(p)) + vec3f(smoothstep(0.35, 0.0, length(p - vec2f(-0.3, -0.2))));
      if (box(p - vec2f(0.0, -0.78), vec2f(0.2, 0.18)) < 0.0) { a = 1.0; col = vec3f(0.85, 0.7, 0.3); }
    }
    case 2u: { // candy cane
      let stem = box(p - vec2f(0.35, 0.25), vec2f(0.18, 0.65));
      let hook = max(abs(length(p - vec2f(-0.05, -0.4)) - 0.4) - 0.18, p.y + 0.4);
      a = step(min(stem, hook), 0.0);
      col = select(vec3f(1.0), vec3f(0.85, 0.08, 0.15), fract((p.x + p.y) * 2.2) > 0.5);
    }
    case 3u: { // wrapped gift
      a = step(box(p, vec2f(0.72)), 0.0);
      if (min(abs(p.x), abs(p.y)) < 0.16) { col = vec3f(1.0, 0.95, 0.75); }
    }
    default: { // star
      let t = atan2(p.x, -p.y);
      let edge = 0.45 + 0.5 * pow(abs(cos(t * 2.5)), 6.0);
      a = step(length(p), edge); col = vec3f(1.0, 0.85, 0.35);
    }
  }
  let alpha = a * o.alpha;
  return vec4f(col * alpha, alpha);
}
`;

const SKY = COMMON + /* wgsl */ `
@vertex fn vs(@builtin(vertex_index) v: u32) -> @builtin(position) vec4f {
  return vec4f(f32((v << 1u) & 2u) * 2.0 - 1.0, f32(v & 2u) * 2.0 - 1.0, 0.0, 1.0);
}
@fragment fn fs(@builtin(position) f: vec4f) -> @location(0) vec4f {
  let uv = f.xy / u.res; let x = f.xy.x / u.res.y; let t = u.time * (0.12 + 0.25 * u.wild);
  var col = mix(vec3f(0.012, 0.02, 0.09), vec3f(0.03, 0.16, 0.14), uv.y);
  // aurora ribbons
  var hues = array<vec3f, 3>(vec3f(0.1, 0.95, 0.5), vec3f(0.75, 0.2, 0.85), vec3f(0.95, 0.2, 0.25));
  for (var k = 0u; k < 3u; k++) {
    let fk = f32(k);
    let y = 0.16 + 0.13 * fk + 0.16 * (noise(vec2f(x * 1.6 + t + fk * 7.0, t * 0.7)) - 0.5);
    let d = uv.y - y;
    let curtain = 0.45 + 0.55 * noise(vec2f(x * 14.0 - t * 3.0, fk * 3.0 + t));
    let glow = select(exp(-d * d * 900.0), exp(-d * d * 60.0), d < 0.0);
    col += hues[k] * glow * curtain * (0.3 + 0.3 * u.wild);
  }
  // stars, twinkling about once a second
  let cell = floor(f.xy / 3.0); let h = hash(cell);
  if (h > 0.9965) { col += vec3f(0.6 + 0.4 * sin(u.time * 2.0 + h * 9000.0)) * (1.0 - uv.y); }
  // moon
  let m = vec2f(x - u.res.x / u.res.y * 0.86, uv.y - 0.15);
  col += vec3f(1.0, 0.93, 0.72) * (smoothstep(0.062, 0.058, length(m)) + 0.16 * exp(-length(m) * 11.0));
  // two rows of pines with fairy lights
  for (var row = 0u; row < 2u; row++) {
    let fr = f32(row);
    let gap = 0.075 + 0.035 * fr; let id = floor(x / gap + fr * 0.5); let lx = fract(x / gap + fr * 0.5) - 0.5;
    let top = 0.78 + 0.07 * fr + 0.08 * hash(vec2f(id, fr));
    let depth = uv.y - top;
    let tier = fract(depth * 26.0);
    if (depth > 0.0 && abs(lx) < depth * 3.4 * (0.6 + 0.4 * tier) + 0.015) {
      col = mix(vec3f(0.02, 0.11, 0.09), vec3f(0.008, 0.045, 0.035), fr);
      let g = f.xy / 11.0; let gh = hash(floor(g) + fr * 31.0);
      if (gh > 0.93 && length(fract(g) - 0.5) < 0.22) {
        var bulbs = array<vec3f, 4>(vec3f(1.0, 0.2, 0.2), vec3f(1.0, 0.8, 0.2), vec3f(0.3, 0.8, 1.0), vec3f(0.4, 1.0, 0.4));
        col = bulbs[u32(gh * 997.0) % 4u] * (0.65 + 0.35 * sin(u.time * 2.5 + gh * 500.0));
      }
    }
  }
  // snow bank
  let bank = 0.955 + 0.018 * noise(vec2f(x * 3.0, 1.0));
  if (uv.y > bank) { col = mix(vec3f(0.75, 0.84, 0.95), vec3f(0.4, 0.52, 0.7), (uv.y - bank) * 16.0); }
  return vec4f(col, 1.0);
}
`;

async function startGPU(back, front) {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) throw new Error(navigator.gpu ? "no GPU adapter" : "navigator.gpu is missing");
  const device = await adapter.requestDevice();
  device.addEventListener("uncapturederror", (e) => console.error("fx: gpu error", e.error.message));
  const format = navigator.gpu.getPreferredCanvasFormat();
  const [bg, fg] = [back, front].map((c) => {
    const ctx = c.getContext("webgpu");
    ctx.configure({ device, format, alphaMode: "premultiplied" });
    return ctx;
  });

  const shader = async (label, code) => {
    const module = device.createShaderModule({ label, code });
    const bad = (await module.getCompilationInfo()).messages.filter((m) => m.type === "error");
    if (bad.length) throw new Error(`${label}: ${bad.map((m) => `${m.lineNum}: ${m.message}`).join("; ")}`);
    return module;
  };
  const [sim, sprites, sky] = await Promise.all([shader("sim", SIM), shader("sprites", SPRITES), shader("sky", SKY)]);

  const uniforms = device.createBuffer({ size: 32, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });
  const data = new Float32Array((SNOW + BURST) * STRIDE);
  for (let i = 0; i < SNOW; i++) {
    const big = Math.random() ** 8;
    data.set([Math.random() * back.width, Math.random() * back.height, 0, 30, 1, 0,
              (0.8 + Math.random() * 1.4 + big * 4) * devicePixelRatio, Math.random()], i * STRIDE);
  }
  const particles = device.createBuffer({ size: data.byteLength, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST });
  device.queue.writeBuffer(particles, 0, data);

  const blend = { color: { srcFactor: "one", dstFactor: "one-minus-src-alpha" },
                  alpha: { srcFactor: "one", dstFactor: "one-minus-src-alpha" } };
  const compute = device.createComputePipeline({ layout: "auto", compute: { module: sim } });
  const draw = (module, topology) => device.createRenderPipeline({
    layout: "auto", vertex: { module }, fragment: { module, targets: [{ format, blend }] }, primitive: { topology },
  });
  const skyPipe = draw(sky, "triangle-list"), spritePipe = draw(sprites, "triangle-strip");
  const bind = (pipe, ...buffers) => device.createBindGroup({
    layout: pipe.getBindGroupLayout(0),
    entries: buffers.map((buffer, binding) => ({ binding, resource: { buffer } })),
  });
  const computeBind = bind(compute, uniforms, particles);
  const skyBind = bind(skyPipe, uniforms);
  const spriteBind = bind(spritePipe, uniforms, particles);

  let cursor = 0;
  burst = (x, y, count, power = 1, kinds = [1, 2, 3, 4]) => {
    if (mode === "still") return;
    const n = Math.min(Math.round(mode === "cozy" ? count / 4 : count), BURST - cursor % BURST);
    const chunk = new Float32Array(n * STRIDE), d = devicePixelRatio;
    for (let i = 0; i < n; i++) {
      const a = Math.random() * Math.PI * 2, s = (80 + Math.random() * 620) * power * d;
      chunk.set([x * d, y * d, Math.cos(a) * s, Math.sin(a) * s - 180 * d * power, 1 + Math.random() * 2,
                 kinds[(Math.random() * kinds.length) | 0], (4 + Math.random() * 9) * d, Math.random()], i * STRIDE);
    }
    device.queue.writeBuffer(particles, (SNOW + (cursor % BURST)) * STRIDE * 4, chunk);
    cursor += n;
  };

  let last = performance.now(), time = 0, level = 0, frameId = 0;
  const frame = (now) => {
    const still = mode === "still";
    const dt = still ? 0 : Math.min((now - last) / 1000, 0.05);
    last = now; time += dt;
    level += (storm - level) * Math.min(1, dt * 2);
    const snow = mode === "unhinged" ? (thinking ? SNOW : SNOW * 0.3) : 3500;
    device.queue.writeBuffer(uniforms, 0, new Float32Array([
      back.width, back.height, mouse[0] * devicePixelRatio, mouse[1] * devicePixelRatio,
      time, dt, level, mode === "unhinged" ? 1 : 0]));
    const enc = device.createCommandEncoder();
    const c = enc.beginComputePass();
    c.setPipeline(compute); c.setBindGroup(0, computeBind);
    c.dispatchWorkgroups(Math.ceil((SNOW + BURST) / 64));
    c.end();
    const pass = (ctx) => enc.beginRenderPass({ colorAttachments: [{
      view: ctx.getCurrentTexture().createView(), clearValue: [0, 0, 0, 0], loadOp: "clear", storeOp: "store" }] });
    const a = pass(bg);
    a.setPipeline(skyPipe); a.setBindGroup(0, skyBind); a.draw(3);
    a.setPipeline(spritePipe); a.setBindGroup(0, spriteBind); a.draw(4, Math.floor(snow));
    a.end();
    const b = pass(fg); // bursts fly over the chat
    if (!still) { b.setPipeline(spritePipe); b.setBindGroup(0, spriteBind); b.draw(4, BURST, 0, SNOW); }
    b.end();
    device.queue.submit([enc.finish()]);
    frameId = still ? 0 : requestAnimationFrame(frame);
  };
  redraw = () => { cancelAnimationFrame(frameId); last = performance.now(); frameId = requestAnimationFrame(frame); };
  device.lost.then((info) => {
    console.error("fx: device lost", info.message);
    cancelAnimationFrame(frameId);
    document.documentElement.classList.remove("fx-gpu");
  });
  redraw();
}

function el(tag, attrs = {}, parent = document.body) {
  const node = Object.assign(document.createElement(tag), attrs);
  parent.append(node);
  return node;
}

function sleigh() {
  if (mode !== "unhinged" || document.hidden || document.querySelector(".fx-sleigh")) return;
  const node = el("div", { className: "fx-sleigh", textContent: "🦌🦌🦌🛷🎅", ariaHidden: "true" });
  const top = 8 + Math.random() * 55;
  node.style.top = top + "vh";
  const flight = node.animate(
    [0, 0.25, 0.5, 0.75, 1].map((k, i) => ({
      transform: `translate(${innerWidth - k * (innerWidth + 260)}px, ${i % 2 ? -50 : 20}px) rotate(${i % 2 ? -7 : 7}deg)`,
    })),
    { duration: 6500, easing: "linear" });
  const drop = setInterval(() => {
    const r = node.getBoundingClientRect();
    burst(r.right - 30, r.top + 30, 6, 0.25, [3, 4]);
  }, 160);
  flight.onfinish = () => { clearInterval(drop); node.remove(); };
}

function lastToolTitle(root) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let found = null;
  while (walker.nextNode()) if (walker.currentNode.textContent.includes("🎁 get_")) found = walker.currentNode;
  return found?.parentElement.getBoundingClientRect();
}

function watchChat(root) {
  const check = () => {
    const text = root.textContent;
    const tools = text.split("🎁 get_").length - 1;
    const busy = text.includes("❄️ Thinking");
    if (tools > toolCount) {
      const r = lastToolTitle(root);
      if (r) burst(r.left + 40, r.top + 10, 450);
      if (mode === "unhinged") {
        root.animate([0, -9, 8, -6, 4, 0].map((x) => ({ transform: `translateX(${x}px)` })), 450);
      }
    }
    if (thinking && !busy) {
      for (const k of [0.2, 0.5, 0.8]) burst(innerWidth * k, innerHeight * 0.4, 300, 1.1, [4, 1]);
      sleigh();
    }
    toolCount = tools; thinking = busy;
    storm = busy && mode === "unhinged" ? 1 : 0;
  };
  new MutationObserver(check).observe(root, { childList: true, subtree: true, characterData: true });
}

function mount(root) {
  const back = el("canvas", { className: "fx-back", ariaHidden: "true" });
  const front = el("canvas", { className: "fx-front", ariaHidden: "true" });
  const fit = () => {
    const d = Math.min(devicePixelRatio, 2);
    for (const c of [back, front]) { c.width = innerWidth * d; c.height = innerHeight * d; }
    redraw();
  };
  fit();
  addEventListener("resize", fit);

  const garland = el("div", { className: "fx-garland", ariaHidden: "true" });
  for (let i = 0; i < 36; i++) el("i", { style: `--i:${i}` }, garland);
  for (const [face, side] of [["⛄", "left"], ["🎅", "right"]]) {
    el("div", { className: `fx-pal fx-${side}`, textContent: face, ariaHidden: "true" });
  }

  const button = el("button", { className: "fx-mode", type: "button", title: "Change the holiday effects" });
  const apply = () => {
    document.documentElement.dataset.fx = mode;
    button.textContent = LABELS[mode];
    if (mode !== "unhinged") document.querySelector(".fx-sleigh")?.getAnimations().forEach((a) => a.finish());
    redraw();
  };
  button.onclick = () => {
    mode = MODES[(MODES.indexOf(mode) + 1) % MODES.length];
    localStorage.setItem("fx-mode", mode);
    apply();
  };
  apply();

  let trail = 0;
  addEventListener("pointermove", (e) => {
    mouse[0] = e.clientX; mouse[1] = e.clientY;
    if (mode === "unhinged" && performance.now() - trail > 45) {
      trail = performance.now();
      burst(e.clientX, e.clientY, 2, 0.15, [4]);
    }
  });
  addEventListener("pointerdown", (e) => mode === "unhinged" && burst(e.clientX, e.clientY, 90, 0.7));
  setInterval(sleigh, 17000);
  setTimeout(sleigh, 2500);
  watchChat(root);

  startGPU(back, front).then(
    () => { document.documentElement.classList.add("fx-gpu"); window.__fx = "webgpu"; console.log("fx: webgpu ok"); },
    (e) => { window.__fx = "fallback: " + e.message; console.warn("fx: fallback,", e.message); });
}

(function wait() {
  const root = document.querySelector(".gradio-container");
  if (root) mount(root); else setTimeout(wait, 100);
})();
