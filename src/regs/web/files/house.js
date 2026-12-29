// The house, cut open and built to scale: one unit is one centimetre, the ground is 0, and the
// cut faces the camera at z = 0. Everything else sits behind it.

import {
  BoxGeometry, BufferAttribute, BufferGeometry, CircleGeometry, Color, CylinderGeometry, DirectionalLight,
  EdgesGeometry, ExtrudeGeometry, HemisphereLight, IcosahedronGeometry, LineBasicMaterial, LineSegments,
  Matrix4, Mesh, MeshLambertMaterial, PCFSoftShadowMap, PerspectiveCamera, Scene, Shape, Vector3, WebGLRenderer,
} from "/files/three/three.module.min.js";

const C = {
  ink: "#2b1a1c", brick: "#cf4a33", brick2: "#b83c28", mortar: "#eb9a84", board: "#e8a548", pale: "#f4c777",
  warm: "#ffd147", block: "#bdb1ab", concrete: "#a79c97", earth: "#5a3433", stone: "#7d5450", soil: "#4d2b2b",
  room: "#fff3e4", wall: "#ffe9d2", glass: "#bfeaf5", water: "#52bdd6", white: "#ffffff", teal: "#1f7d86",
  tile: "#c6e4e1", grass: "#93a84a", leaf: "#7f9a3b", leaf2: "#95b04a", fence: "#e0a066", rug: "#f0b6a2", fire: "#ff8a2a",
};
const DEEP = 380;  // front to back
const BACK = -DEEP + 35;  // the inside face of the back wall
const STEPS = 14;
const RISE = 270 / STEPS;

/* ---------- Building blocks, joined into one mesh so that a phone can draw it ---------- */

class Pile {
  constructor() { this.at = []; this.normal = []; this.colour = []; this.lines = []; }

  add(shape, colour, { move = new Matrix4(), edges = true } = {}) {
    const solid = (shape.index ? shape.toNonIndexed() : shape).applyMatrix4(move);
    const { position, normal } = solid.attributes;
    const { r, g, b } = new Color(colour);
    for (const value of position.array) this.at.push(value);
    for (const value of normal.array) this.normal.push(value);
    for (let n = 0; n < position.count; n++) this.colour.push(r, g, b);
    if (edges) for (const value of new EdgesGeometry(solid, 30).attributes.position.array) this.lines.push(value);
    solid.dispose();
  }

  // The left, bottom and front of the box, then its width, height and depth.
  box(x, y, z, w, h, d, colour, options) {
    this.add(new BoxGeometry(w, h, d).translate(x + w / 2, y + h / 2, z - d / 2), colour, options);
  }

  // A flat shape, given as corners, pushed back from z.
  slab(corners, z, d, colour, options) {
    const shape = new Shape();
    corners.forEach(([x, y], n) => (n ? shape.lineTo(x, y) : shape.moveTo(x, y)));
    this.add(new ExtrudeGeometry(shape, { depth: d, bevelEnabled: false }).translate(0, 0, z - d), colour, options);
  }

  pole(x, y, z, r, h, colour, { top = r, sides = 16, ...options } = {}) {
    this.add(new CylinderGeometry(top, r, h, sides).translate(x, y + h / 2, z), colour, options);
  }

  ball(x, y, z, r, colour, stretch = 1) {
    this.add(new IcosahedronGeometry(r, 1).scale(1, stretch, 1).translate(x, y, z), colour, { edges: false });
  }

  line(...points) {
    for (let n = 1; n < points.length; n++) this.lines.push(...points[n - 1], ...points[n]);
  }

  // A rail between two points in the same plane.
  rail([x1, y1], [x2, y2], z, thick, colour) {
    const long = Math.hypot(x2 - x1, y2 - y1);
    const move = new Matrix4().makeRotationZ(Math.atan2(y2 - y1, x2 - x1)).setPosition((x1 + x2) / 2, (y1 + y2) / 2, z);
    this.add(new BoxGeometry(long, thick, thick), colour, { move, edges: false });
  }

  meshes(ink) {
    const solid = new BufferGeometry();
    for (const [name, values] of [["position", this.at], ["normal", this.normal], ["color", this.colour]]) {
      solid.setAttribute(name, new BufferAttribute(new Float32Array(values), 3));
    }
    const mesh = new Mesh(solid, new MeshLambertMaterial({ vertexColors: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));
    mesh.castShadow = mesh.receiveShadow = true;
    const edges = new BufferGeometry();
    edges.setAttribute("position", new BufferAttribute(new Float32Array(this.lines), 3));
    return [mesh, new LineSegments(edges, new LineBasicMaterial({ color: ink, transparent: true, opacity: 0.55 }))];
  }
}

const range = (from, to, step) => Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, n) => from + n * step);

/* ---------- The parts of the house ---------- */

// An outside wall: brick, insulation, block and plaster. "side" is 1 when the outside is on the left.
function wall(p, x, bottom, top, side, z = 1.5, d = DEEP) {
  const layers = [[10, C.brick], [13, C.warm], [10, C.block], [2, C.room]];
  let at = x;
  for (const [w, colour] of side > 0 ? layers : [...layers].reverse()) {
    p.box(at, bottom, z, w, top - bottom, d, colour);
    at += w;
  }
}

// Courses of brick on a wall that faces left or right, with a few odd ones.
function bricks(p, x, bottom, top, z1, z2, side) {
  const thick = 0.6;
  for (const y of range(bottom + 15, top - 8, 15)) {
    p.box(side > 0 ? x - thick : x, y, z1, thick, 1.4, z1 - z2, C.mortar, { edges: false });
    for (let z = z1 - ((y * 7) % 60); z > z2 + 30; z -= 60) {
      if (Math.round(z + y * 3) % 4 === 0) p.box(side > 0 ? x - thick : x, y - 13, z, thick, 12, 26, C.brick2, { edges: false });
    }
  }
}

function deck(p, x, y, w, z = 1.5, d = DEEP - 35) {
  p.box(x, y - 4, z, w, 4, d, C.board);
  p.box(x, y - 29, z, w, 4, d, C.white);
  for (const n of range(x + 12, x + w - 10, 38)) p.box(n, y - 25, z, 6, 21, d, C.pale);
  p.box(x, y - 25, z - 8, w, 21, d - 8, C.wall, { edges: false });
}

function windowPane(p, x, y, z, w, h, bars = 1) {
  p.box(x - 6, y - 6, z + 4, w + 12, h + 12, 4, C.white);
  p.box(x, y, z + 5, w, h, 2, C.glass);
  for (const n of range(1, bars, 1)) p.box(x + (w * n) / (bars + 1) - 2, y, z + 7, 4, h, 3, C.white);
}

function ground(p) {
  p.box(-800, -225, 0, 2290, 217, 760, C.earth);
  p.box(-800, -8, 0, 2290, 8, 760, C.grass);
  p.box(-800, -225, 0.4, 2290, 45, 2, C.soil, { edges: false });
  for (const n of range(0, 46, 1)) {
    const [x, y] = [((n * 397) % 2200) - 760, -40 - ((n * 83) % 170)];
    p.add(new CircleGeometry(4 + (n % 5) * 2, 9).translate(x, y, 0.9), C.stone, { edges: false });
  }
  for (const x of [0, 865, 1335]) {
    p.box(x - 14, -100, 2.5, 63, 30, 20, C.concrete);
    wall(p, x, -70, 2, x ? -1 : 1, 1.5, 20);
  }
  for (const [x, w] of [[35, 830], [900, 435]]) {
    p.box(x, -28, 1.2, w, 16, 10, C.stone);
    p.box(x, -12, 1.5, w, 15, DEEP, C.concrete);
    p.box(x, 3, 1.5, w, 8, DEEP, C.warm);
    p.box(x, 11, 1.5, w, 4, DEEP, C.board);
  }
  // Soakaway and the pipe to it
  p.box(-620, -198, 2, 120, 120, 90, C.water);
  for (const n of range(0, 120, 20)) p.line([-620 + n, -198, 2.2], [-620 + n, -78, 2.2]);
  for (const n of range(0, 120, 20)) p.line([-620, -198 + n, 2.2], [-500, -198 + n, 2.2]);
  p.slab([[-500, -96], [-24, -58], [-24, -48], [-500, -86]], 2, 8, C.concrete);
  // Garden
  for (const x of range(-796, -30, 19)) p.box(x, 0, -738, 17, 180, 4, C.fence);
  for (const x of range(-796, -30, 152)) p.box(x, 0, -742, 12, 190, 10, C.board);
  p.pole(-430, 0, -470, 15, 190, C.ink, { top: 9, sides: 8, edges: false });
  for (const [x, y, z, r, colour] of [[-430, 300, -470, 120, C.leaf], [-500, 255, -440, 80, C.leaf2], [-355, 250, -440, 82, C.leaf2], [-420, 385, -480, 78, C.leaf2]]) p.ball(x, y, z, r, colour);
  for (const [x, z, r] of [[-745, -690, 46], [-660, -700, 34], [-90, -690, 40], [-170, -700, 30]]) p.ball(x, 24, z, r, C.leaf);
  for (const n of range(0, 5, 1)) p.box(-120 - n * 78, 0, -300 - (n % 2) * 16, 56, 3, 46, C.concrete);
}

function shell(p) {
  // Back walls and the gable
  p.box(35, 15, BACK, 830, 515, 8, C.room);
  p.box(0, 0, -DEEP + 10, 900, 530, 10, C.brick);
  p.slab([[20, 528], [880, 528], [450, 895]], -DEEP + 10, 10, C.wall);
  // Left wall, with a door to the balcony. Right wall, with a door to the bathroom.
  wall(p, 0, 2, 285, 1); wall(p, 0, 495, 530, 1); wall(p, 0, 285, 495, 1, 1.5, 62); wall(p, 0, 285, 495, 1, -200, DEEP - 200);
  bricks(p, 0, 2, 285, 1, -DEEP, 1); bricks(p, 0, 285, 530, -202, -DEEP, 1);
  wall(p, 865, 215, 530, -1); wall(p, 865, 2, 215, -1, 1.5, 120); wall(p, 865, 2, 215, -1, -205, DEEP - 205);
  p.box(6, 287, -62, 5, 206, 66, C.glass); p.box(6, 287, -134, 5, 206, 66, C.glass);
  windowPane(p, 98, 110, BACK, 124, 110);
  // Floors. The upstairs one has an opening for the stairs.
  deck(p, 35, 285, 379); deck(p, 756, 285, 109); deck(p, 426, 285, 330, -118, DEEP - 153);
  deck(p, 35, 530, 830);
  // Wall down the middle, with the chimney breast
  p.box(414, 15, 1.5, 12, 241, DEEP - 35, C.room); p.box(414, 285, 1.5, 12, 216, DEEP - 35, C.room);
  p.box(378, 15, -140, 40, 241, 110, C.brick); p.box(384, 285, -140, 32, 216, 110, C.room);
  // Loft insulation
  for (const x of range(40, 852, 29)) {
    p.add(new CylinderGeometry(15, 15, DEEP - 14, 10).rotateX(Math.PI / 2).translate(x + 5, 541, -(DEEP - 14) / 2 + 1), C.warm, { edges: false });
  }
}

function roof(p) {
  const rise = 410 / 495, y = (x) => 925 - Math.abs(x - 450) * rise;
  for (const side of [-1, 1]) {
    const at = (n) => 450 + side * n;  // n is the distance from the ridge
    p.slab([[at(0), y(at(0)) - 20], [at(500), y(at(500)) - 20], [at(500), y(at(500))], [at(0), y(at(0))]], 6, DEEP + 12, C.board);
    for (const n of range(0, 480, 24)) {
      const [a, b] = [at(n), at(n + 27)];
      p.slab([[a, y(a)], [b, y(b)], [b, y(b) + 9], [a, y(a) + 4]], 12, DEEP + 24, (n / 24) % 2 ? C.brick : C.brick2);
    }
  }
  p.box(441, 924, 13, 18, 9, DEEP + 26, C.brick2);
  // Chimney
  p.box(385, 800, -150, 72, 215, 92, C.brick);
  for (const n of range(815, 1005, 15)) p.box(384.4, n, -149.4, 73.2, 1.4, 93.2, C.mortar, { edges: false });
  p.box(378, 1012, -143, 86, 12, 106, C.concrete);
  for (const z of [-175, -217]) p.pole(421, 1024, z, 14, 38, C.brick, { top: 11 });
  // Gutter and downpipe
  p.box(-60, 494, 6, 12, 10, DEEP + 12, C.ink);
  p.box(-14, -52, -258, 9, 540, 9, C.ink, { edges: false }); p.rail([-54, 496], [-10, 478], -262, 9, C.ink);
}

function extension(p) {
  const deep = 300, back = -deep + 35;
  p.box(900, 15, back, 435, 230, 8, C.room); p.box(900, 0, -deep + 10, 470, 280, 10, C.brick);
  wall(p, 1335, 2, 285, -1, 1.5, deep);
  p.box(900, 245, 1.5, 435, 5, deep - 35, C.white); p.box(900, 250, 1.5, 435, 24, deep - 35, C.warm);
  for (const x of range(915, 1325, 40)) p.box(x, 250, 2, 6, 24, 8, C.pale);
  p.box(896, 285, 5, 482, 9, deep + 8, C.ink);
  p.box(900, 274, 1.8, 435, 11, deep - 30, C.board);
  // Tiles
  p.box(900, 15, back + 1.5, 435, 120, 1.5, C.tile); p.box(1333, 15, 1.2, 2, 120, deep - 35, C.tile);
  for (const y of range(35, 135, 20)) { p.line([900, y, back + 1.8], [1333, y, back + 1.8]); p.line([1332.8, y, 1], [1332.8, y, back]); }
  for (const x of range(920, 1325, 20)) p.line([x, 15, back + 1.8], [x, 135, back + 1.8]);
  const z = back + 2;
  // Basin, mirror, toilet, bath and socket
  p.pole(1040, 15, z + 22, 13, 62, C.white, { top: 9 }); p.box(1008, 77, z + 48, 64, 18, 48, C.white); p.box(1014, 90, z + 42, 52, 5.5, 30, C.tile); p.box(1037, 95, z + 9, 6, 14, 6, C.ink); p.box(1037, 105, z + 20, 6, 4, 15, C.ink);
  p.box(1012, 140, z + 3, 56, 72, 3, C.glass);
  p.box(1132, 52, z + 18, 50, 48, 18, C.white); p.pole(1157, 15, z + 40, 15, 34, C.white, { top: 21 }); p.pole(1157, 49, z + 42, 24, 7, C.white);
  p.box(1258, 15, -80, 75, 55, 183, C.white); p.box(1267, 62, -90, 57, 8.6, 163, C.water); p.box(1292, 70, z + 14, 6, 16, 6, C.ink); p.box(1292, 82, z + 28, 6, 4, 20, C.ink);
  p.box(953, 57, z + 2.5, 14, 9, 2.5, C.white); p.line([957.5, 60, z + 2.8], [957.5, 63, z + 2.8]); p.line([962.5, 60, z + 2.8], [962.5, 63, z + 2.8]);
  p.box(1322, 200, -130, 13, 34, 34, C.white); for (const y of range(206, 228, 5)) p.line([1321.8, y, -134], [1321.8, y, -160]);
  p.box(1370, 206, -132, 10, 24, 30, C.white);
  p.box(925, 15.2, -60, 120, 2, 110, C.rug);
  // Car charger
  p.box(1370, 110, -60, 14, 34, 24, C.white); p.box(1384, 118, -66, 1.5, 8, 12, C.teal);
}

function stairs(p) {
  const going = 22, slope = RISE / going;
  for (const n of range(0, STEPS - 2, 1)) p.box(470 + n * going, 15 + n * RISE, -14, going + 3, RISE, 84, n % 2 ? C.board : C.pale);
  p.slab([[470, 15], [488, 15], [756, 15 + 268 * slope], [756, 285 - RISE + 4], [470 + 262, 285 - RISE]], -12, 88, C.board);
  for (const n of range(0, STEPS - 2, 2)) p.box(479 + n * going, 15 + (n + 1) * RISE, -16, 3, 88, 3, C.ink, { edges: false });
  p.rail([478, 15 + RISE + 88], [754, 15 + RISE + 88 + 276 * slope], -17.5, 7, C.teal);
  // Rail round the opening upstairs
  p.box(426, 372, -116, 334, 6, 6, C.teal); for (const x of range(436, 756, 16)) p.box(x, 285, -118, 3, 88, 3, C.ink, { edges: false });
}

function rooms(p) {
  // Living room
  p.box(90, 15.2, -110, 215, 2, 150, C.rug);
  p.box(95, 27, -250, 170, 32, 78, C.teal); p.box(95, 27, -315, 170, 68, 22, C.teal); p.box(82, 20, -250, 18, 58, 87, C.teal); p.box(260, 20, -250, 18, 58, 87, C.teal);
  p.box(103, 59, -254, 75, 9, 60, "#2b929c"); p.box(182, 59, -254, 75, 9, 60, "#2b929c"); p.box(108, 68, -290, 34, 30, 12, C.warm);
  p.box(140, 45, -140, 90, 5, 55, C.board); for (const [x, z] of [[144, -144], [221, -144], [144, -188], [221, -188]]) p.box(x, 17, z, 5, 28, 5, C.board);
  p.box(168, 50, -160, 24, 4, 18, C.brick);
  p.pole(62, 15, -285, 14, 3, C.ink); p.pole(62, 18, -285, 2, 128, C.ink, { edges: false }); p.pole(62, 146, -285, 24, 32, C.warm, { top: 13 });
  p.box(262, 125, BACK + 4, 62, 46, 4, C.board); p.box(267, 130, BACK + 5, 52, 36, 3, C.rug);
  p.box(322, 23, -160, 52, 56, 62, C.ink); p.box(330, 34, -159, 36, 32, 2, C.fire); p.box(338, 34, -158.4, 20, 16, 2, C.warm); for (const x of [326, 364]) p.box(x, 15, -164, 5, 8, 50, C.ink);
  p.pole(348, 79, -192, 7, 86, C.ink, { edges: false }); p.box(342, 158, -186, 40, 13, 13, C.ink, { edges: false });
  // Hall: front door, mat, coats
  p.box(596, 15, BACK + 5, 92, 208, 5, C.white); p.box(602, 15, BACK + 7, 80, 202, 5, C.teal); p.box(616, 135, BACK + 8, 52, 62, 2, C.glass); p.box(616, 35, BACK + 8, 52, 80, 2, "#2b929c"); p.pole(674, 108, BACK + 11, 4, 5, C.warm);
  p.box(592, 15.2, -240, 100, 2, 60, C.rug);
  // Bedroom: escape window with one side open, bed, wardrobe
  windowPane(p, 228, 395, BACK, 112, 82); p.box(281, 395, BACK + 8, 7, 82, 4, C.white);
  p.add(new BoxGeometry(45, 78, 4).translate(22.5, 0, 0), C.glass, { move: new Matrix4().makeRotationY(-2.1).setPosition(289, 436, BACK + 10) });
  p.box(212, 285, -225, 170, 16, 105, C.board); p.box(214, 301, -227, 166, 20, 101, C.white); p.box(214, 303, -224, 112, 21, 106, C.brick); p.box(336, 321, -238, 34, 10, 76, C.white); p.box(380, 285, -223, 8, 70, 109, C.board);
  p.box(44, 285, -245, 84, 185, 90, C.board); p.line([86, 285, -244.6], [86, 470, -244.6]); for (const x of [80, 90]) p.box(x, 372, -243, 3, 18, 3, C.ink);
  p.box(150, 285.2, -70, 150, 2, 110, C.teal);
  // Landing: the big window and its guarding
  windowPane(p, 610, 320, BACK, 128, 170);
  p.box(596, 392, BACK + 16, 156, 6, 6, C.ink); p.box(596, 292, BACK + 15, 156, 4, 4, C.ink); for (const x of range(598, 750, 10)) p.box(x, 285, BACK + 15, 3, 110, 3, C.ink, { edges: false });
  p.pole(820, 285, -290, 18, 30, C.brick, { top: 22 }); for (const [x, y, r] of [[820, 345, 30], [806, 372, 22], [832, 378, 24]]) p.ball(x, y, -290, r, C.leaf, 1.2);
  // Loft
  p.box(500, 556, -120, 62, 42, 60, C.board); p.box(575, 556, -140, 50, 32, 50, "#cf8a4b"); p.box(515, 598, -130, 40, 26, 40, "#cf8a4b"); p.box(250, 556, -130, 80, 38, 50, "#7b9aa0"); p.box(660, 556, -200, 44, 30, 44, C.teal);
}

function balcony(p) {
  p.box(-150, 268, -40, 150, 17, 200, C.concrete);
  for (const z of [-60, -220]) p.slab([[0, 200], [0, 212], [-100, 268], [-116, 268]], z, 8, C.ink);
  const bar = (x, z, w, d) => p.box(x, 285, z, w, 104, d, C.ink, { edges: false });
  for (const x of range(-148, -8, 14)) { bar(x, -42, 3, 3); bar(x, -235, 3, 3); }
  for (const z of range(42, 236, 14)) bar(-149, -z, 3, 3);
  p.box(-152, 389, -40, 152, 6, 7, C.teal); p.box(-152, 389, -232, 152, 6, 7, C.teal); p.box(-153, 389, -40, 7, 6, 200, C.teal);
  p.pole(-40, 285, -205, 14, 30, C.brick, { top: 18 }); p.ball(-40, 340, -205, 26, C.leaf2, 1.3);
  p.box(-110, 317, -120, 44, 5, 44, C.board); for (const [x, z] of [[-108, -122], [-72, -122], [-108, -158], [-72, -158]]) p.box(x, 285, z, 4, 32, 4, C.board);
}

/* ---------- What can be asked about, and where to look ---------- */

// "view" is the middle of the shot, its width and height, and how far round and up the camera is.
// A dimension is drawn only when the reply mentions what is in "say".
export const PARTS = {
  railing: {
    label: "Balcony railing", at: [-150, 340, -40], tag: [-230, 215, -40],
    view: { middle: [-115, 350, -120], size: [560, 330], turn: -30, lift: 12 },
    ask: "How high should the railing on my balcony be?",
    dims: [{ say: /1100mm/, from: [-176, 285, -240], to: [-176, 395, -240], text: "1100mm", side: -1 }],
  },
  escape: {
    label: "Escape window", at: [312, 440, BACK + 6], tag: [235, 650, 0],
    view: { middle: [270, 400, BACK], size: [330, 260], turn: -9, lift: 3 },
    ask: "How big does a bedroom window have to be to climb out of in a fire?",
    dims: [
      { say: /450mm wide/, from: [289, 490, BACK + 12], to: [334, 490, BACK + 12], text: "450mm or more" },
      { say: /1100mm/, from: [186, 285, BACK + 12], to: [186, 395, BACK + 12], text: "1100mm at most" },
      { say: /0\.33/, note: [314, 432, BACK + 12], text: "0.33m²" },
    ],
  },
  summer: {
    label: "Big upstairs window", at: [690, 440, BACK + 6], tag: [745, 650, 0],
    view: { middle: [635, 400, BACK], size: [440, 270], turn: 8, lift: 3 },
    ask: "A big upstairs window in my new house has to open wide to let heat out in summer. How high should the guarding be, and is that the same as the ordinary rule for windows?",
    dims: [
      { say: /1\.1m/, from: [580, 285, BACK + 14], to: [580, 395, BACK + 14], text: "1.1m", side: -1 },
      { say: /800mm/, from: [770, 285, BACK + 14], to: [770, 365, BACK + 14], text: "800mm" },
    ],
  },
  stairs: {
    label: "Stairs", at: [600, 150, -14], tag: [540, 262, 0],
    view: { middle: [625, 165, -40], size: [430, 350], turn: -16, lift: 8 },
    ask: "How steep can the stairs in my house be?",
    dims: [{ say: /42/, angle: [490, 15, 0], text: "42° at most" }],
  },
  fan: {
    label: "Bathroom fan", at: [1322, 218, -146], tag: [1330, 440, 0],
    view: { middle: [1235, 170, -150], size: [330, 260], turn: -32, lift: 5 },
    ask: "How strong should the extractor fan in my bathroom be?",
    dims: [{ say: /15 litres/, note: [1240, 205, -146], text: "15 litres a second" }],
  },
  socket: {
    label: "Socket near a bath", at: [1275, 66, -140], tag: [1060, 345, 0],
    view: { middle: [1115, 115, -200], size: [500, 270], turn: -8, lift: 7 },
    ask: "How close to the bath can I put a normal socket?",
    dims: [{ say: /3m/, from: [958, 118, -258], to: [1258, 118, -258], text: "3m or more" }],
  },
  foundations: {
    label: "Foundations", at: [882, -85, 3], tag: [1010, -165, 0],
    view: { middle: [925, -20, 0], size: [420, 300], turn: -20, lift: 9 },
    ask: "How deep should the foundations be on clay soil?",
    dims: [{ say: /1\.0m/, from: [942, 0, 4], to: [942, -100, 4], text: "0.75m to 1.0m" }],
  },
  soakaway: {
    label: "Soakaway", at: [-560, -135, 3], tag: [-400, -180, 0],
    view: { middle: [-280, 20, -60], size: [760, 480], turn: -14, lift: 11 },
    ask: "How far from the house should a soakaway be?",
    dims: [{ say: /5m/, from: [-500, -150, 4], to: [0, -150, 4], text: "5m or more" }],
  },
  fence: {
    label: "Garden fence", at: [-640, 150, -736], tag: [-650, 285, -736],
    view: { middle: [-520, 130, -600], size: [560, 420], turn: -22, lift: 12 },
    ask: "How high can I build my garden fence without permission?",
    dims: [],
  },
  // These have no label. A page found by searching points at one of them.
  roof: { view: { middle: [450, 720, -100], size: [760, 480], turn: -28, lift: 20 } },
  wall: { view: { middle: [60, 130, 0], size: [330, 330], turn: -30, lift: 8 } },
  floor: { view: { middle: [230, 30, -60], size: [420, 260], turn: -18, lift: 16 } },
  stove: { view: { middle: [330, 110, -150], size: [280, 260], turn: -18, lift: 6 } },
  door: { view: { middle: [630, 120, BACK], size: [330, 270], turn: -4, lift: 5 } },
  charger: { view: { middle: [1360, 120, -60], size: [280, 280], turn: 38, lift: 8 } },
  toilet: { view: { middle: [1130, 90, -250], size: [380, 250], turn: -12, lift: 10 } },
};
export const PLACE = {
  A: "foundations", B1: "escape", C: "floor", D: "wall", E: "wall", F1: "fan", G: "toilet", H: "soakaway",
  J: "stove", K: "stairs", L1: "roof", M1: "door", O: "summer", P: "socket", Q: "door", S: "charger", T: "toilet",
};
// On a wide screen the garden leaves room for the question box above it.
const WHOLE = { middle: [330, 375, -150], size: [2330, 1470], turn: -20, lift: 9, right: true };
const WHOLE_SMALL = { middle: [560, 430, -150], size: [1680, 1300], turn: -20, lift: 9 };

/* ---------- The camera and the labels ---------- */

const still = matchMedia("(prefers-reduced-motion: reduce)");
const small = matchMedia("(max-width: 1199px)");
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);

export class House {
  // Throws if the browser can't draw in 3D.
  constructor(holder, marks, tags) {
    Object.assign(this, { holder, marks, tags, part: null, dims: [], turned: [0, 0] });
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFSoftShadowMap;
    this.renderer.domElement.setAttribute("aria-hidden", "true");
    holder.prepend(this.renderer.domElement);
    this.camera = new PerspectiveCamera(20, 1, 100, 20000);

    const pile = new Pile();
    for (const build of [ground, shell, roof, extension, stairs, rooms, balcony]) build(pile);
    this.scene = new Scene();
    this.scene.add(...pile.meshes(C.ink), new HemisphereLight("#fffaf4", "#f6d8c8", 2.9));
    const sun = new DirectionalLight("#fff4e2", 1.8);
    sun.position.set(-700, 1500, 1900);
    sun.target.position.set(350, 200, -200);
    sun.castShadow = true;
    sun.shadow.mapSize.set(4096, 4096);
    Object.assign(sun.shadow.camera, { left: -1500, right: 1500, top: 1100, bottom: -1100, near: 200, far: 5000 });
    sun.shadow.bias = -0.0006;
    sun.shadow.normalBias = 1.5;
    this.scene.add(sun, sun.target);
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.shadowMap.needsUpdate = true;

    this.pose = null;
    new ResizeObserver(() => this.resize()).observe(holder);
    this.resize();
    this.drag();
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.holder;
    if (!w || !h) return;
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    if (!this.moving) this.look(this.aim());
  }

  // Where the camera must be for the shot to fit the space it has.
  aim() {
    const { middle, size, turn, lift, right } = this.part ? PARTS[this.part].view : small.matches ? WHOLE_SMALL : WHOLE;
    const [w, h] = size, tall = Math.max(h, w / this.camera.aspect);
    const pose = { middle: new Vector3(...middle), turn: turn + this.turned[0], lift: lift + this.turned[1], tall, aside: 0 };
    if (right) pose.aside = -(tall * this.camera.aspect - w) / 2;
    return pose;
  }

  look(pose) {
    this.pose = pose;
    const { middle, tall, aside } = pose, turn = (pose.turn * Math.PI) / 180, lift = (pose.lift * Math.PI) / 180;
    const away = tall / 2 / Math.tan((this.camera.fov * Math.PI) / 360);
    const side = new Vector3(Math.cos(turn), 0, -Math.sin(turn)).multiplyScalar(aside);
    const target = middle.clone().add(side);
    this.camera.position.set(Math.sin(turn) * Math.cos(lift), Math.sin(lift), Math.cos(turn) * Math.cos(lift)).multiplyScalar(away).add(target);
    this.camera.near = Math.max(20, away - 2500);
    this.camera.far = away + 4000;
    this.camera.updateProjectionMatrix();
    this.camera.lookAt(target);
    this.camera.updateMatrixWorld();
    this.renderer.render(this.scene, this.camera);
    this.label();
  }

  go(part) {
    this.part = part;
    this.dims = [];
    this.turned = [0, 0];
    cancelAnimationFrame(this.moving);
    this.moving = 0;
    const from = this.pose, to = this.aim(), began = performance.now();
    if (still.matches || !from) return this.look(to);
    const frame = (time) => {
      const t = Math.min(1, Math.max(0, (time - began) / 1400)), k = ease(t), mix = (a, b) => a + (b - a) * k;
      this.moving = t < 1 ? requestAnimationFrame(frame) : 0;
      this.look({
        middle: from.middle.clone().lerp(to.middle, k), turn: mix(from.turn, to.turn), lift: mix(from.lift, to.lift),
        tall: from.tall * (to.tall / from.tall) ** k, aside: mix(from.aside, to.aside),
      });
      if (t === 1) this.resize();
    };
    this.moving = requestAnimationFrame(frame);
  }

  // Draw the measurements that the reply gives.
  measure(said) {
    this.dims = this.part ? (PARTS[this.part].dims ?? []).filter((dim) => dim.say.test(said)) : [];
    if (!this.moving) this.look(this.pose);
  }

  drag() {
    let from = null;
    const { domElement: canvas } = this.renderer;
    canvas.addEventListener("pointerdown", (event) => {
      if (this.moving) return;
      from = [event.clientX, event.clientY, ...this.turned];
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!from) return;
      const limit = (value, low, high) => Math.min(high, Math.max(low, value));
      const { lift } = this.part ? PARTS[this.part].view : WHOLE;
      this.turned = [
        limit(from[2] - (event.clientX - from[0]) / 5, -40, 65),
        event.pointerType === "touch" ? from[3] : limit(from[3] + (event.clientY - from[1]) / 5, 1 - lift, 45),
      ];
      this.look(this.aim());
    });
    for (const end of ["pointerup", "pointercancel"]) canvas.addEventListener(end, () => { from = null; });
  }

  // From the model to the page, in pixels.
  spot(point) {
    const { x, y } = new Vector3(...point).project(this.camera);
    return [((x + 1) / 2) * this.holder.clientWidth, ((1 - y) / 2) * this.holder.clientHeight];
  }

  label() {
    if (this.part || small.matches) {
      this.marks.innerHTML = this.dims.map((dim) => this.dimension(dim)).join("");
      return;
    }
    this.marks.innerHTML = [...this.tags.children].map((button) => {
      const { at, tag } = PARTS[button.dataset.part];
      const [x, y] = this.spot(tag), [px, py] = this.spot(at);
      button.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`;
      return `<path class="lead" d="M${x} ${y}L${px} ${py}"/><circle cx="${px}" cy="${py}" r="5"/>`;
    }).join("");
  }

  dimension({ from, to, note, angle, text, side = 1 }) {
    const words = ([x, y], anchor) => `<text x="${x}" y="${y}" text-anchor="${anchor}">${text}</text>`;
    if (note) return words(this.spot(note), "middle");
    if (angle) {
      const [x, y, z] = angle, end = Math.atan(RISE / 22);
      const round = (r, turn) => this.spot([x + r * Math.cos(turn), y + r * Math.sin(turn), z]);
      const arc = range(0, 12, 1).map((n) => round(110, (end * n) / 12));
      const [wx, wy] = round(122, end / 2.6);
      return `<path class="run" pathLength="1" d="M${round(165, 0)}L${this.spot(angle)}L${round(165, end)}M${arc.join("L")}"/>` + words([wx, wy], "start");
    }
    const [a, b] = [this.spot(from), this.spot(to)];
    const long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, along = [(b[0] - a[0]) / long, (b[1] - a[1]) / long];
    const flat = Math.abs(along[0]) > Math.abs(along[1]);
    const tick = ([x, y]) => `M${x - along[1] * 12} ${y + along[0] * 12}L${x + along[1] * 12} ${y - along[0] * 12}M${x - 7} ${y + 7}L${x + 7} ${y - 7}`;
    const middle = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    return `<path class="run" pathLength="1" d="M${a}L${b}"/><path d="${tick(a)}${tick(b)}"/>`
      + (flat ? words([middle[0], middle[1] - 14], "middle") : words([middle[0] + 13 * side, middle[1] + 7], side > 0 ? "start" : "end"));
  }
}
