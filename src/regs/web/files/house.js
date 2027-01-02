// A house built of every page of the guides, and the page with the answer, which comes off it.
// A page is 1 wide. The front wall is at z = 0, and everything else is behind it.

import {
  CanvasTexture, Color, DoubleSide, Group, InstancedBufferAttribute, InstancedMesh, LinearMipmapLinearFilter,
  Matrix4, Mesh, MeshBasicMaterial, MultiplyBlending, PerspectiveCamera, PlaneGeometry, Quaternion, Raycaster,
  Scene, ShaderMaterial, SRGBColorSpace, TextureLoader, Vector2, Vector3, WebGLRenderer,
} from "/files/three/three.module.min.js";

const TALL = 102 / 72;  // the height of a page, as in wall.py
const PX = 1.06, PY = TALL + 0.07;  // from one page to the next
const FRONT = 26, SIDE = 38, ROWS = 15;  // pages along the front, along the side and up
const WIDE = FRONT * PX, WALL = ROWS * PY, PITCH = (44 * Math.PI) / 180;
const RISE = Math.tan(PITCH) * (WIDE / 2), HEIGHT = WALL + RISE;
const CENTRE = new Vector3(WIDE * 0.56, HEIGHT * 0.46, -SIDE * PX * 0.36);
const PAPER = "#050506";

// Openings in the walls: the first column and row, then how many pages wide and high.
const DOOR = [11, 0, 4, 6];
const FRONT_WINDOWS = [[3, 2, 5, 4], [18, 2, 5, 4], [3, 9, 5, 4], [11, 9, 4, 4], [18, 9, 5, 4]];
const SIDE_WINDOWS = [3, 12, 21, 30].flatMap((column) => [[column, 2, 5, 4], [column, 9, 5, 4]]);

const turned = (x, y, z, angle) => new Quaternion().setFromAxisAngle(new Vector3(x, y, z), angle);
const FORWARD = turned(0, 1, 0, 0), EAST = turned(0, 1, 0, Math.PI / 2), FLAT = turned(1, 0, 0, -Math.PI / 2);

const still = matchMedia("(prefers-reduced-motion: reduce)");
const small = matchMedia("(max-width: 800px)");
const limit = (value, low, high) => Math.min(high, Math.max(low, value));
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
// The same odd number every time for the same page, so that the house is always the same one.
const odd = (page, n) => { const x = Math.sin(page * 127.1 + n * 311.7) * 43758.5453; return x - Math.floor(x); };

/* ---------- Where every page goes ---------- */

function plan(total) {
  const places = [];
  const put = (x, y, z, turn, shade, gable = 0) => places.push({ at: new Vector3(x, y, z), turn, shade, gable });
  const open = (column, row, holes) => holes.some(([x, y, w, h]) => column >= x && column < x + w && row >= y && row < y + h);

  for (let row = ROWS - 1; row >= 0; row--) {
    for (let n = 0; n < FRONT; n++) if (!open(n, row, [DOOR, ...FRONT_WINDOWS])) put((n + 0.5) * PX, (row + 0.5) * PY, 0, FORWARD, 1);
  }
  for (let row = Math.floor(RISE / PY); row >= 0; row--) {
    const count = Math.min(FRONT, 2 * Math.ceil((RISE - row * PY) / Math.tan(PITCH) / PX));
    for (let n = 0; n < count; n++) put(WIDE / 2 + (n - (count - 1) / 2) * PX, WALL + (row + 0.5) * PY, 0, FORWARD, 1, 1);
  }
  for (let row = ROWS - 1; row >= 0; row--) {
    for (let n = 0; n < SIDE; n++) if (!open(n, row, SIDE_WINDOWS)) put(WIDE, (row + 0.5) * PY, -(n + 0.5) * PX, EAST, 0.72);
  }
  // The roof: pages overlap like tiles, each row resting on the one below.
  const slope = EAST.clone().multiply(turned(1, 0, 0, -(Math.PI / 2 - PITCH) + 0.07)), step = 1.2;
  const rows = Math.floor((WIDE / 2 / Math.cos(PITCH) + 1.9) / step);
  for (let row = 0; row < rows; row++) {
    const down = row * step + 0.66;
    for (let n = 0; n < SIDE + 2; n++) {
      put(WIDE / 2 + down * Math.cos(PITCH) + 0.1, HEIGHT + 0.45 - down * Math.sin(PITCH), 1.06 - (n + (row % 2 ? 0.5 : 0) + 0.5) * PX, slope, 0.5);
    }
  }
  const [x, z] = [WIDE * 0.74, -9];
  for (let row = 0; row < 6; row++) {
    const y = WALL + RISE * 0.4 + (row + 0.5) * PY;
    for (let n = 0; n < 3; n++) {
      put(x + (n + 0.5) * PX, y, z, FORWARD, 0.9);
      put(x + 3 * PX, y, z - (n + 0.5) * PX, EAST, 0.62);
    }
  }
  // Whatever is left makes the garden path.
  for (let n = 0; places.length < total; n++) put((DOOR[0] + 0.5 + (n % 4)) * PX, 0.02, 1.6 + Math.floor(n / 4) * PY, FLAT, 0.55);
  return places.slice(0, total);
}

/* ---------- Every page is the same rectangle, drawn once for each, with its own part of the picture ---------- */

const VERTEX = `
  attribute vec2 cell; attribute vec3 from; attribute float shade, shine, grow, delay, gable;
  uniform float time; uniform vec2 cells;
  varying vec2 spot; varying float light, lit; varying vec3 edge;
  void main() {
    spot = (cell + uv) / cells;
    float there = 1. - pow(1. - clamp((time - delay) / 1.1, 0., 1.), 3.);
    vec3 corner = position * (1. + grow * 1.5);
    corner.z += grow * 3.2;
    vec3 world = (instanceMatrix * vec4(corner, 1.)).xyz, middle = instanceMatrix[3].xyz, arm = world - middle;
    float a = (1. - there) * 5.;
    arm.xy = mat2(cos(a), sin(a), -sin(a), cos(a)) * arm.xy;
    edge = vec3(world.xy, gable * step(.999, there) * (1. - min(1., grow * 9.)));
    light = mix(shade, 1., min(1., grow));
    lit = shine * smoothstep(0., .25, there);
    gl_Position = projectionMatrix * viewMatrix * vec4(mix(from, middle, there) + arm, 1.);
  }`;
// The pages at the top of the front wall are cut along the slope of the roof.
const FRAGMENT = `
  uniform sampler2D map; varying vec2 spot; varying float light, lit; varying vec3 edge;
  void main() {
    if (edge.z > .5 && edge.y > ${HEIGHT.toFixed(3)} - abs(edge.x - ${(WIDE / 2).toFixed(3)}) * ${Math.tan(PITCH).toFixed(4)}) discard;
    gl_FragColor = vec4(mix(vec3(.02, .02, .024), texture2D(map, spot).rgb * light, lit), 1.);
  }`;

function windowLight() {
  const canvas = Object.assign(document.createElement("canvas"), { width: 64, height: 64 }), pen = canvas.getContext("2d");
  const warm = pen.createRadialGradient(32, 20, 4, 32, 30, 48);
  for (const [at, colour] of [[0, "#ffe9b8"], [0.5, "#ffc566"], [1, "#d98a2e"]]) warm.addColorStop(at, colour);
  pen.fillStyle = warm;
  pen.fillRect(0, 0, 64, 64);
  pen.fillStyle = "#2a1c10";
  pen.fillRect(30.5, 0, 3, 64);
  pen.fillRect(0, 25, 64, 3);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  return texture;
}

export class House {
  // Throws if the browser can't draw in 3D. `room` gives the height of the words above and below.
  constructor(canvas, { total, across, room }) {
    Object.assign(this, { canvas, total, room, view: "home", turn: [0, 0], lamp: 1, lampGoal: 1, began: 0, glide: null });
    this.renderer = new WebGLRenderer({ canvas, antialias: true });
    this.scene = new Scene();
    this.scene.background = new Color(PAPER);
    this.camera = new PerspectiveCamera(24, 1, 1, 900);
    this.loader = new TextureLoader();
    this.loaded = new Map();
    this.build(across);
    this.lights();
    this.sheet = new Group();
    this.face = new Mesh(new PlaneGeometry(1, TALL), new MeshBasicMaterial({ depthTest: false, transparent: true }));
    this.face.renderOrder = 10;
    this.marks = new Group();
    this.sheet.add(this.face, this.marks);
    this.sheet.visible = false;
    this.scene.add(this.sheet);
    this.drag();
    addEventListener("resize", () => this.resize());
    this.resize();
    requestAnimationFrame((now) => this.draw(now));
  }

  build(across) {
    const { total } = this, down = Math.ceil(total / across);
    this.places = plan(total);
    const each = (size, fill = 0) => new Float32Array(total * size).fill(fill);
    const own = { cell: each(2), from: each(3), shade: each(1), delay: each(1), gable: each(1), shine: each(1, 1), grow: each(1) };
    this.now = { shine: own.shine, grow: own.grow };
    this.goal = { shine: each(1, 1), grow: each(1) };
    // If the picture can't be had, the pages are plain white.
    const blank = new CanvasTexture(Object.assign(document.createElement("canvas"), { width: 1, height: 1 }));
    const pen = blank.image.getContext("2d");
    pen.fillStyle = "#e9e8e4";
    pen.fillRect(0, 0, 1, 1);
    const start = () => { this.began = performance.now(); };
    const map = this.loader.load("/wall.webp", start, undefined, () => { this.paper.uniforms.map.value = blank; start(); });
    map.minFilter = LinearMipmapLinearFilter;
    map.anisotropy = 8;
    this.paper = new ShaderMaterial({
      side: DoubleSide, vertexShader: VERTEX, fragmentShader: FRAGMENT,
      uniforms: { map: { value: map }, time: { value: 0 }, cells: { value: new Vector2(across, down) } },
    });
    this.page = new PlaneGeometry(1, TALL);
    this.house = new InstancedMesh(this.page, this.paper, total);
    const matrix = new Matrix4(), size = new Vector3(1, 1, 1);
    this.places.forEach(({ at, turn, shade, gable }, n) => {
      const crooked = turn.clone().multiply(turned(0, 0, 1, (odd(n, 1) - 0.5) * 0.035));
      this.house.setMatrixAt(n, matrix.compose(at, crooked, size));
      own.cell.set([n % across, down - 1 - Math.floor(n / across)], n * 2);
      own.shade[n] = shade * (0.94 + odd(n, 2) * 0.06);
      own.gable[n] = gable;
      const angle = odd(n, 3) * 2 * Math.PI, far = 30 + odd(n, 4) * 50;
      own.from.set([WIDE / 2 + Math.cos(angle) * far, odd(n, 5) * 60 - 6, Math.sin(angle) * far * 0.7], n * 3);
      own.delay[n] = 0.1 + (Math.max(0, at.y) / HEIGHT) * 1.7 + odd(n, 6) * 0.35;
    });
    for (const [name, values] of Object.entries(own)) {
      this.page.setAttribute(name, new InstancedBufferAttribute(values, values.length / total));
    }
    this.house.frustumCulled = false;
    this.house.computeBoundingSphere();
    this.scene.add(this.house);
  }

  // The windows, the door and its handle.
  lights() {
    this.lamps = [];
    const pane = ([column, row, w, h], east, look) => {
      const mesh = new Mesh(new PlaneGeometry(w * PX + 0.1, h * PY + 0.1), new MeshBasicMaterial(look));
      const along = (column + w / 2) * PX, y = (row + h / 2) * PY;
      if (east) mesh.quaternion.copy(EAST);
      mesh.position.set(east ? WIDE - 0.5 : along, y, east ? -along : -0.5);
      this.scene.add(mesh);
      this.lamps.push([mesh.material, mesh.material.color.clone()]);
    };
    const map = windowLight();
    for (const hole of FRONT_WINDOWS) pane(hole, false, { map });
    for (const hole of SIDE_WINDOWS) pane(hole, true, { map, color: "#d8cbbb" });
    pane(DOOR, false, { color: "#0a7d3c" });
    const handle = new Mesh(new PlaneGeometry(0.34, 0.34), new MeshBasicMaterial({ color: "#ffd98a" }));
    handle.position.set((DOOR[0] + 3.4) * PX, 2.7 * PY, -0.4);
    this.scene.add(handle);
    this.lamps.push([handle.material, handle.material.color.clone()]);
  }

  /* ---------- What the page can ask for ---------- */

  // Light these pages and dim the rest. Without any, light them all.
  light(pages, { dim = 1, grow = 0, lamps = 1 } = {}) {
    for (let n = 0; n < this.total; n++) {
      const on = !pages || pages.has(n);
      this.goal.shine[n] = on ? 1 : dim;
      this.goal.grow[n] = on && pages ? grow : 0;
    }
    this.lampGoal = lamps;
  }

  // "home", "wall" while it searches, or "page" when the answer is beside it.
  go(view, ms) {
    this.view = view;
    if (view !== "page") { this.lifted = null; this.sheet.visible = false; }
    const to = this.aim();
    if (still.matches) { this.pose = to; this.glide = null; } else this.glide = { from: { ...this.pose }, to, began: performance.now(), ms };
  }

  load(source) {
    if (!this.loaded.has(source)) {
      const texture = this.loader.load(source);
      texture.colorSpace = SRGBColorSpace;
      texture.anisotropy = 16;
      this.loaded.set(source, texture);
    }
    return this.loaded.get(source);
  }

  // Take a page off the house, hold it up, and mark the quote. Each box is left, top, right and bottom.
  lift(page, source, boxes) {
    const same = this.lifted?.page === page, now = performance.now();
    this.go("page", 1500);
    this.light(new Set(), { dim: 0.13, lamps: 0.1 });
    this.goal.shine[page] = 0;
    this.face.material.map = this.load(source);
    this.face.material.needsUpdate = true;
    this.sheet.visible = true;
    this.lifted = { page, boxes, began: same ? this.lifted.began : now, mark: now + (same ? 250 : 1450) };
    for (const mark of this.marks.children) { mark.geometry.dispose(); mark.material.dispose(); }
    this.marks.clear();
    for (const [left, top, right, bottom] of boxes) {
      const look = { color: "#ffe03a", blending: MultiplyBlending, premultipliedAlpha: true, transparent: true, depthTest: false };
      const mark = new Mesh(new PlaneGeometry(right - left + 0.006, (bottom - top) * TALL), new MeshBasicMaterial(look));
      mark.position.set(0, (0.5 - (top + bottom) / 2) * TALL, 0.0001);
      mark.renderOrder = 11;
      mark.visible = false;
      this.marks.add(mark);
    }
  }

  // Which page is under the pointer, if any.
  under(x, y) {
    if (this.view === "page" || this.glide || this.held) return null;
    const ray = new Raycaster();
    ray.setFromCamera(new Vector2((x / this.w) * 2 - 1, 1 - (y / this.h) * 2), this.camera);
    return ray.intersectObject(this.house)[0]?.instanceId ?? null;
  }

  /* ---------- Drawing ---------- */

  resize() {
    [this.w, this.h] = [innerWidth, innerHeight];
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.setSize(this.w, this.h, false);
    this.camera.aspect = this.w / this.h;
    this.pose = this.aim();
    this.glide = null;
  }

  // How large the house is on the screen, and how far from the middle.
  aim() {
    const { w, h } = this, [top, foot] = this.room(), phone = small.matches;
    let space = { x: 0, y: top, w, h: h - top - (phone ? foot : 0), zoom: 1 };
    if (this.view !== "home") space = phone ? { x: 0, y: 40, w, h: h * 0.48 - 40, zoom: 1 } : { x: w * 0.3, y: 10, w: w * 0.7, h: h - 30, zoom: 1 };
    if (this.view === "page" && !phone) space = { x: w * 0.28, y: -h * 0.1, w: w * 0.8, h: h * 1.2, zoom: 1.15 };
    return {
      unit: Math.max((HEIGHT * 1.36) / Math.max(space.h, 120), 62 / space.w) / space.zoom,
      right: space.x + space.w / 2 - w / 2,
      down: space.y + space.h / 2 - h / 2,
    };
  }

  draw(now) {
    requestAnimationFrame((next) => this.draw(next));
    if (this.glide) {
      const { from, to, began, ms } = this.glide, t = limit((now - began) / ms, 0, 1);
      for (const name in to) this.pose[name] = from[name] + (to[name] - from[name]) * ease(t);
      if (t === 1) this.glide = null;
    }
    const time = !this.began ? 0 : still.matches ? 99 : (now - this.began) / 1000;
    this.paper.uniforms.time.value = time;
    this.aimCamera(now);
    this.fade(time);
    if (this.lifted) this.hold(now);
    this.renderer.render(this.scene, this.camera);
  }

  aimCamera(now) {
    const { camera, pose, w, h } = this, sway = still.matches ? 0 : Math.sin(now / 4200) * 4;
    const round = ((38 + this.turn[0] + sway) * Math.PI) / 180, up = ((9 + this.turn[1]) * Math.PI) / 180;
    const far = (pose.unit * h) / 2 / Math.tan((camera.fov * Math.PI) / 360);
    camera.position.set(Math.sin(round) * Math.cos(up), Math.sin(up), Math.cos(round) * Math.cos(up)).multiplyScalar(far).add(CENTRE);
    camera.near = Math.max(1, far - 90);
    camera.far = far + 200;
    camera.lookAt(CENTRE);
    camera.setViewOffset(w, h, -pose.right, -pose.down, w, h);
    camera.updateMatrixWorld();
  }

  // Move every page a little closer to how bright and how large it should be.
  fade(time) {
    const pace = still.matches ? 1 : 0.12;
    for (const name of ["shine", "grow"]) {
      const now = this.now[name], goal = this.goal[name];
      let moved = false;
      for (let n = 0; n < this.total; n++) {
        const left = goal[n] - now[n];
        if (!left) continue;
        now[n] = Math.abs(left) < 0.004 ? goal[n] : now[n] + left * pace;
        moved = true;
      }
      if (moved) this.page.attributes[name].needsUpdate = true;
    }
    this.lamp += (this.lampGoal - this.lamp) * pace;
    const lit = this.lamp * limit((time - 2.3) / 0.8, 0, 1);
    for (const [material, colour] of this.lamps) material.color.copy(colour).multiplyScalar(lit);
  }

  // The page in front: from its place on the house to flat on the screen, with the quote in the middle.
  hold(now) {
    const { camera, pose, w, h, lifted: { page, boxes, began, mark } } = this, phone = small.matches;
    const k = still.matches ? 1 : ease(limit((now - began) / 1500, 0, 1));
    const space = phone ? { x: 0, w, h: h * 0.48 } : { x: w * 0.46, w: w * 0.54, h };
    const size = Math.min(space.w * (phone ? 1.5 : 0.94), 820), near = camera.near + 4;
    const unit = (2 * near * Math.tan((camera.fov * Math.PI) / 360)) / h;
    const middle = boxes.length ? (boxes[0][1] + boxes.at(-1)[3]) / 2 : phone ? 0.24 : 0.5;
    const across = phone && boxes.length ? (Math.min(...boxes.map((b) => b[0])) + Math.max(...boxes.map((b) => b[2]))) / 2 - 0.5 : 0;
    const x = space.x + space.w / 2 - across * size - w / 2 - pose.right;
    const y = space.h * (boxes.length ? 0.46 : 0.5) - (middle - 0.5) * TALL * size - h / 2 - pose.down;
    const [right, up, back] = [new Vector3(), new Vector3(), new Vector3()];
    camera.matrixWorld.extractBasis(right, up, back);
    const front = camera.position.clone().addScaledVector(back, -near).addScaledVector(right, x * unit).addScaledVector(up, -y * unit);
    const { at, turn } = this.places[page];
    this.sheet.position.lerpVectors(at, front, k);
    this.sheet.quaternion.slerpQuaternions(turn, camera.quaternion, Math.min(1, k * 1.2));
    this.sheet.scale.setScalar(1 + (size * unit - 1) * k);
    // The marker is drawn along each line in turn.
    const drawn = still.matches ? 1 : limit((now - mark) / 480, 0, 1);
    this.marks.children.forEach((line, n) => {
      const part = limit(drawn * boxes.length - n, 0, 1), [left, , end] = boxes[n];
      line.visible = part > 0;
      line.scale.x = Math.max(0.001, part);
      line.position.x = left - 0.5 + ((end - left) * part) / 2;
    });
  }

  drag() {
    const { canvas } = this;
    canvas.addEventListener("pointerdown", (event) => {
      this.held = [event.clientX, event.clientY, ...this.turn];
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!this.held) return;
      const [x, y, round, up] = this.held;
      this.turn = [
        limit(round - (event.clientX - x) / 6, -32, 42),
        event.pointerType === "touch" ? up : limit(up + (event.clientY - y) / 8, -7, 30),
      ];
    });
    for (const end of ["pointerup", "pointercancel"]) canvas.addEventListener(end, () => { this.held = null; });
  }
}
