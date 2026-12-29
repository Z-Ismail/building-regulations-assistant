// The house, cut through and drawn to scale: one unit is one centimetre and the ground is 0.

const C = {
  ink: "#2b1a1c", brick: "#c8402b", mortar: "#e58a72", board: "#e39a3b", grain: "#a8641c", warm: "#ffcf3f",
  block: "#b9aca6", concrete: "#9b8f8b", earth: "#4b2a2a", stone: "#6d4643", room: "#fff8ef", far: "#fdebd9",
  glass: "#bfe3ea", water: "#5fb9cf", paper: "#ffffff", teal: "#1f6f78", sky: "#f6bfae", haze: "#eea893", leaf: "#7c8f3c",
};
const box = (x, y, w, h, fill, more = "") => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" ${more}/>`;
const path = (d, fill = "none", more = "") => `<path d="${d}" fill="${fill}" ${more}/>`;
const line = (d, colour = C.ink, width = 2, more = "") => path(d, "none", `stroke="${colour}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" ${more}`);
const each = (from, to, step, draw) => {
  let out = "";
  for (let n = from; n <= to; n += step) out += draw(n);
  return out;
};
const outline = `stroke="${C.ink}" stroke-width="2.5" stroke-linejoin="round"`;
const bricks = (x, top, bottom, width = 10) =>
  box(x, top, width, bottom - top, C.brick) + line(each(top + 7.5, bottom, 7.5, (y) => `M${x} ${y}h${width}`), C.mortar, 1);

// An outside wall: brick, insulation, block. "side" is 1 when the outside is on the left.
function wall(x, top, bottom, side) {
  const [brick, block] = side > 0 ? [x, x + 25] : [x + 25, x];
  return box(x + 10, top, 15, bottom - top, C.warm)
    + line(each(top + 6, bottom - 6, 12, (y) => `M${x + 11} ${y}l13 6l-13 6`), "#d99c12", 1)
    + box(block, top, 10, bottom - top, C.block) + bricks(brick, top, bottom)
    + line(`M${x} ${top}V${bottom}M${x + 35} ${top}V${bottom}`, C.ink, 2.5);
}
const footing = (x) => box(x - 14, 70, 63, 30, C.concrete, outline);
const joists = (x, y, width) =>
  box(x, y, width, 4, C.board, outline) + box(x, y + 4, width, 21, C.far)
  + each(x + 20, x + width - 12, 40, (n) => box(n, y + 4, 5, 21, C.board, `stroke="${C.ink}" stroke-width="1.5"`))
  + box(x, y + 25, width, 5, C.paper, `stroke="${C.ink}" stroke-width="1.5"`);

// Roof
const SLOPE = 410 / 495;
const roofY = (x) => -915 + Math.abs(x - 450) * SLOPE;
const slope = (from, to, up, down) =>
  `M${from} ${roofY(from) - up}L${to} ${roofY(to) - up}V${roofY(to) + down}L${from} ${roofY(from) + down}Z`;

const STEPS = 14;
const RISE = 270 / STEPS;
const flight = () => {
  let top = "M470 -15";
  for (let n = 0; n < STEPS; n++) top += `v${-RISE}${n < STEPS - 1 ? "h22" : ""}`;
  return `${top}v24L488 -15Z`;
};

function house() {
  const far = [
    // The street behind
    path("M-3000 0V-250h260l90 -70l90 70h170v-60l110 -85l110 85v60h240l80 -60l80 60h250l100 -80l100 80h180v-50l120 -95l120 95v50h1900l100 -80l100 80h200l90 -70l90 70h900V0Z", C.haze),
    each(-760, -70, 16, (x) => box(x, -178, 13, 178, "#d98b6f")),
    path("M-420 0V-150", "none", `stroke="${C.ink}" stroke-width="12"`),
    path("M-420 -110l-46 -56M-420 -130l44 -52", "none", `stroke="${C.ink}" stroke-width="7"`),
    path("M-420 -390c62 -8 104 34 98 88c44 26 34 92 -18 98c-22 34 -88 36 -112 8c-60 14 -104 -34 -84 -80c-28 -54 40 -112 116 -114Z", C.leaf),
    path("M-420 -390c62 -8 104 34 98 88c44 26 34 92 -18 98c-22 34 -60 32 -72 20c60 -40 60 -140 -8 -206Z", "#66782f"),
  ].join("");

  const ground = [
    box(-6000, 0, 12000, 6000, C.earth),
    each(0, 60, 1, (n) => `<circle cx="${((n * 397) % 2700) - 950}" cy="${60 + ((n * 211) % 620)}" r="${4 + (n % 5) * 2}" fill="${C.stone}"/>`),
    line("M-6000 0H0M1370 0H6000", C.leaf, 9),
  ].join("");

  const rooms = [
    box(0, -560, 900, 545, C.room), box(900, -250, 470, 235, C.room),
    path(`M10 -555L450 ${roofY(450)}L890 -555Z`, C.far),
    box(900, -135, 435, 120, "#cfe5e2"),
    line(each(925, 1330, 25, (x) => `M${x} -135V-15`) + each(-115, -30, 20, (y) => `M900 ${y}H1335`), "#fff", 1.5),
  ].join("");

  const furniture = [
    // Living room: window, picture, sofa, lamp, stove
    box(110, -215, 110, 105, C.glass, outline), line("M165 -215V-110M110 -165H220"),
    path("M80 -15v-52q0 -14 14 -14h8v-26q0 -14 16 -14h116q16 0 16 14v26h8q14 0 14 14v52Z", C.teal, outline),
    line("M104 -80v26h142v-26M175 -54v-60"),
    line("M57 -15V-165M45 -15h24"), path("M42 -165l8 -30h16l8 30Z", C.warm, outline),
    box(318, -78, 56, 55, C.ink), box(326, -66, 40, 30, "#ff8a2a"), path("M334 -36q0 -14 12 -24q12 12 12 24Z", C.warm),
    line("M326 -23v8M366 -23v8"), path("M340 -78V-150H395", "none", `stroke="${C.ink}" stroke-width="11"`),
    // Hall: front door
    box(776, -215, 82, 200, C.teal, outline), box(790, -198, 54, 60, C.glass, outline), box(790, -122, 54, 84, "none", outline),
    // Bedroom: escape window, bed
    box(228, -478, 112, 91, C.paper, outline), box(234, -471, 44, 76, C.glass), box(289, -470, 45, 75, C.glass, outline),
    path("M289 -470l-22 12v75l22 -12Z", C.paper, `${outline} fill-opacity=".85"`),
    path("M196 -285v-34h184v34M378 -319V-352h7V-285M196 -319q0 -14 16 -14h166", C.board, outline),
    path("M200 -319q0 -13 14 -13h118v13Z", C.brick, outline), path("M336 -322v-10q0 -8 8 -8h32v18Z", C.paper, outline),
    // Landing: the big window, with its guarding
    box(756, -495, 104, 175, C.glass, outline), line("M808 -495V-320"), path("M756 -495l-26 14v175l26 -14Z", C.glass, `${outline} fill-opacity=".8"`),
    line("M750 -395H863M750 -292H863", C.ink, 5) + line(each(760, 860, 10, (x) => `M${x} -395V-292`), C.ink, 2.5),
    // Bathroom
    path("M1010 -15l8 -62h44l8 62Z", C.paper, outline), path("M994 -97h92q-4 24 -26 24h-40q-22 0 -26 -24Z", C.paper, outline), line("M1040 -97v-16h14", C.ink, 5),
    box(1012, -205, 56, 66, C.glass, outline),
    path("M1140 -15l6 -26q-22 -4 -22 -18h70q0 24 -18 30l4 14Z", C.paper, outline), box(1190, -100, 20, 50, C.paper, outline), box(1122, -65, 74, 7, C.paper, outline),
    path("M1262 -50H1333V-32q0 11 -12 11h-47q-12 0 -12 -11Z", C.water),
    path("M1260 -70h7v36q0 8 8 8h45q8 0 8 -8v-36h7v40q0 15 -15 15h-45q-15 0 -15 -15Z", C.paper, outline), line("M1335 -96h-22v12", C.ink, 5),
    box(953, -66, 14, 9, C.paper, outline), line("M957 -61.500h2M961 -61.500h2", C.ink, 2.5),
    // Loft
    box(520, -592, 60, 40, C.board, outline) + line("M550 -592v40"), box(588, -582, 46, 30, "#cf8a4b", outline), box(270, -588, 70, 36, "#7b9aa0", outline),
  ].join("");

  const structure = [
    // Ground floor: boards, insulation, concrete
    ...[[35, 865], [935, 435 + 900]].map(([a, b]) => {
      const from = a === 935 ? 900 : a;
      return box(from, 12, b - from, 16, C.stone) + box(from, -3, b - from, 15, C.concrete, outline) + box(from, -12, b - from, 9, C.warm) + box(from, -15, b - from, 4, C.board, outline);
    }),
    footing(0), footing(865), footing(1335),
    wall(0, -530, 70, 1), wall(865, -530, 70, -1), wall(1335, -285, 70, -1),
    // Door from the hall to the bathroom, and the one from the bedroom to the balcony
    box(863, -215, 39, 200, C.room), line("M863 -215h39", C.ink, 4), line("M866 -215V-15M899 -215V-15", C.board, 5),
    box(-2, -495, 39, 210, C.sky), box(-2, -497, 39, 6, C.concrete, outline), box(12, -491, 6, 206, C.glass, outline),
    // Upstairs floor, with the stairs coming through it
    joists(35, -285, 350), joists(756, -285, 109), box(455, -285, 15, 30, C.board, outline),
    joists(35, -530, 830),
    // Loft insulation
    path("M20 -532V-556" + each(20, 860, 28, (x) => `q7 -9 14 0t14 0`) + "V-532Z", C.warm, outline),
    // Chimney
    box(385, -960, 70, 945, C.ink), bricks(385, -960, -15), bricks(445, -960, -15), box(395, -985, 50, 970, "#3a2527"),
    line("M385 -960V-15M455 -960V-15"), box(378, -972, 84, 12, C.concrete, outline), path("M402 -972l5 -40h26l5 40Z", C.brick, outline),
    // Stairs
    path(flight(), C.board, outline),
    line(`M481 -118L745 ${-118 - 264 * (RISE / 22)}V-285M481 -118V${-15 - RISE}`, C.ink, 5),
    line(each(1, 11, 1, (n) => `M${481 + n * 22} ${-15 - RISE * (n + 1)}v${-103 + RISE}`), C.ink, 2.5),
    // Roof: rafters, then tiles
    path(slope(-45, 378, 0, 17), C.board, outline), path(slope(462, 945, 0, 17), C.board, outline),
    path(slope(-55, 378, 9, 0), C.brick, outline), path(slope(462, 955, 9, 0), C.brick, outline),
    each(-40, 360, 24, (x) => line(`M${x} ${roofY(x) - 9}v9`, C.ink, 1.5)) + each(476, 944, 24, (x) => line(`M${x} ${roofY(x) - 9}v9`, C.ink, 1.5)),
    // Bathroom roof
    box(900, -285, 470, 8, C.ink), box(900, -277, 470, 20, C.warm, outline), each(925, 1330, 40, (x) => box(x, -277, 5, 20, C.board)), box(900, -257, 435, 6, C.paper, outline),
    // Fan
    box(1332, -232, 42, 22, C.paper, outline), box(1318, -238, 15, 34, C.paper, outline), line("M1322 -231h7M1322 -224h7M1322 -217h7M1322 -211h7", C.ink, 1.5), line("M1374 -232l12 8M1374 -224l12 8", C.ink, 2.5),
    // Balcony
    box(-150, -285, 150, 17, C.concrete, outline), line("M0 -212L-92 -268", C.ink, 7),
    line("M-146 -285V-395", C.ink, 6), line("M-152 -396H0", C.ink, 7), line(each(-132, -8, 11, (x) => `M${x} -395V-285`), C.ink, 2.5),
    path("M-52 -285v-36h34l-5 36Z", C.brick, outline), path("M-35 -321q-34 -22 -22 -54q18 12 22 34q4 -34 26 -40q8 40 -26 60Z", C.leaf),
    // Gutter, downpipe and soakaway
    path("M-62 -508h18v8q0 8 -9 8t-9 -8Z", C.ink), line("M-52 -494L-14 -470V52L-500 92", "#9a6a60", 6),
    box(-620, 78, 120, 120, C.water, outline), line(each(-600, -510, 20, (x) => `M${x} 78v120`) + each(98, 190, 20, (y) => `M-620 ${y}h120`), C.ink, 2),
    // Fence post, and a car charger
    box(-706, -180, 12, 240, C.board, outline), box(-712, -186, 24, 7, C.board, outline), path("M-722 20h44v44h-44Z", C.concrete, outline),
    box(1370, -140, 17, 30, C.paper, outline), line("M1379 -110q-4 70 22 62q14 -6 4 -50h-18", C.ink, 3.5),
  ].join("");
  return far + ground + rooms + furniture + structure;
}

// A dimension line with a tick at each end. "say" is what the reply must mention before it is drawn.
const PARTS = {
  railing: {
    label: "Balcony railing", at: [-120, -330], tag: [-95, -205], view: [-230, -520, 330, 300],
    ask: "How high should the railing on my balcony be?",
    dims: [{ say: /1100mm/, from: [-172, -285], to: [-172, -395], text: "1100mm" }],
  },
  escape: {
    label: "Escape window", at: [310, -440], tag: [250, -625], view: [130, -540, 290, 275],
    ask: "How big does a bedroom window have to be to climb out of in a fire?",
    dims: [
      { say: /450mm wide/, from: [289, -484], to: [334, -484], text: "450mm or more" },
      { say: /1100mm/, from: [180, -285], to: [180, -395], text: "1100mm at most" },
      { say: /0\.33/, note: [311, -430], text: "0.33m²" },
    ],
  },
  summer: {
    label: "Big upstairs window", at: [812, -440], tag: [815, -640], view: [560, -520, 350, 270],
    ask: "A big upstairs window in my new house has to open wide to let heat out in summer. How high should the guarding be, and is that the same as the ordinary rule for windows?",
    dims: [
      { say: /1\.1m/, from: [702, -285], to: [702, -395], text: "1.1m" },
      { say: /800mm/, from: [596, -285], to: [596, -365], text: "800mm" },
    ],
  },
  stairs: {
    label: "Stairs", at: [600, -150], tag: [630, -330], view: [440, -400, 420, 410],
    ask: "How steep can the stairs in my house be?",
    dims: [{ say: /42/, angle: [492, -15], text: "42° at most" }],
  },
  fan: {
    label: "Bathroom fan", at: [1325, -222], tag: [1320, -450], view: [1130, -310, 290, 210],
    ask: "How strong should the extractor fan in my bathroom be?",
    dims: [{ say: /15 litres/, note: [1245, -205], text: "15 litres a second" }],
  },
  socket: {
    label: "Socket near a bath", at: [960, -62], tag: [1020, -350], view: [890, -270, 490, 300],
    ask: "How close to the bath can I put a normal socket?",
    dims: [{ say: /3m/, from: [960, -122], to: [1260, -122], text: "3m or more" }],
  },
  foundations: {
    label: "Foundations", at: [882, 85], tag: [1010, 165], view: [770, -110, 400, 300],
    ask: "How deep should the foundations be on clay soil?",
    dims: [{ say: /1\.0m/, from: [940, 0], to: [940, 100], text: "0.75m to 1.0m" }],
  },
  soakaway: {
    label: "Soakaway", at: [-560, 135], tag: [-560, 255], view: [-660, -190, 740, 430],
    ask: "How far from the house should a soakaway be?",
    dims: [{ say: /5m/, from: [-500, 145], to: [0, 145], text: "5m or more" }],
  },
  fence: {
    label: "Garden fence", at: [-700, -150], tag: [-650, -245], view: [-840, -300, 480, 380],
    ask: "How high can I build my garden fence without permission?",
    dims: [],
  },
  // These have no tag. A page found by searching points at one of them.
  roof: { view: [180, -1020, 560, 520] },
  wall: { view: [-90, -260, 330, 330] },
  floor: { view: [60, -120, 420, 260] },
  stove: { view: [250, -260, 250, 270] },
  door: { view: [650, -260, 300, 270] },
  charger: { view: [1230, -240, 260, 270] },
  toilet: { view: [980, -230, 380, 240] },
};
const PLACE = {
  A: "foundations", B1: "escape", C: "floor", D: "wall", E: "wall", F1: "fan", G: "toilet", H: "soakaway",
  J: "stove", K: "stairs", L1: "roof", M1: "door", O: "summer", P: "socket", Q: "door", S: "charger", T: "toilet",
};

function measure({ from, to, note, angle, text }, unit) {
  const px = (n) => n * unit;
  const words = (x, y, anchor) =>
    `<text x="${x}" y="${y}" text-anchor="${anchor}" font-size="${px(21)}" stroke-width="${px(6)}">${text}</text>`;
  if (note) return words(note[0], note[1], "middle");
  if (angle) {
    const [x, y] = angle, r = 105, turn = Math.atan(RISE / 22);
    const [ex, ey] = [x + r * Math.cos(turn), y - r * Math.sin(turn)];
    return line(`M${x} ${y}H${x + 150}M${x} ${y}L${x + 1.35 * (ex - x)} ${y + 1.35 * (ey - y)}M${x + r} ${y}A${r} ${r} 0 0 0 ${ex} ${ey}`, "currentColor", px(3)) + words(x + r + px(10), y - px(26), "start");
  }
  const flat = from[1] === to[1], t = px(7);
  const tick = ([x, y]) => `M${x - t} ${y + t}L${x + t} ${y - t}` + (flat ? `M${x} ${y - 2 * t}v${4 * t}` : `M${x - 2 * t} ${y}h${4 * t}`);
  const middle = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2];
  return line(`M${from}L${to}${tick(from)}${tick(to)}`, "currentColor", px(3), 'class="run" pathLength="1"')
    + (flat ? words(middle[0], middle[1] - px(12), "middle") : words(middle[0] + px(11), middle[1] + px(7), "start"));
}
