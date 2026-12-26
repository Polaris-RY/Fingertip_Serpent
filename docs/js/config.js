export const BASE_WIDTH = 1280;
export const BASE_HEIGHT = 720;
export const HUD_TOP_H = 0; // DOM HUD sits cleanly on top of canvas viewport
export const PLAY_PADDING = 26;
export const PLAY_TOP_PAD = 122; // Leaves room for floating top bar + Goal/Quest pills
export const PLAY_BOTTOM_PAD = 56; // Leaves room for bottom hint bar

export const SENSITIVITY_PRESETS = [
  { label: "LOW", marginX: 0.04, marginY: 0.05, minAlpha: 0.25, maxAlpha: 0.65 },
  { label: "MED", marginX: 0.10, marginY: 0.12, minAlpha: 0.35, maxAlpha: 0.85 },
  { label: "HIGH", marginX: 0.16, marginY: 0.18, minAlpha: 0.48, maxAlpha: 0.96 },
];

export const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

export const CHARACTERS = [
  {
    id: "emerald",
    name: "EMERALD",
    perk: "Classic balanced feel",
    tailColor: "#2da5b9",
    headColor: "#b4ff5f",
    outlineColor: "#1a2814",
    spineColor: "#cdffa5",
    accentColor: "#78ffaf",
    eatBonusRadius: 0,
    comboBonusSec: 0,
    bonusSpark: false,
  },
  {
    id: "sakura",
    name: "SAKURA",
    perk: "+15% snack pickup reach",
    tailColor: "#f578b9",
    headColor: "#ffbed7",
    outlineColor: "#461c41",
    spineColor: "#ffe1f0",
    accentColor: "#ffa5d2",
    eatBonusRadius: 12,
    comboBonusSec: 0,
    bonusSpark: false,
  },
  {
    id: "cyber",
    name: "CYBER",
    perk: "+0.8s combo window",
    tailColor: "#9650e6",
    headColor: "#5febff",
    outlineColor: "#37142d",
    spineColor: "#befaff",
    accentColor: "#5ae1ff",
    eatBonusRadius: 0,
    comboBonusSec: 0.8,
    bonusSpark: false,
  },
  {
    id: "solar",
    name: "SOLAR",
    perk: "Dragon horns · extra sparks",
    tailColor: "#eb4b2d",
    headColor: "#ffd755",
    outlineColor: "#411616",
    spineColor: "#fff5b4",
    accentColor: "#ffcd5f",
    eatBonusRadius: 0,
    comboBonusSec: 0,
    bonusSpark: true,
  },
];

export const LEVELS = [
  {
    index: 0,
    name: "CLASSIC",
    tagline: "Goal 10 · 1 slow patrol NPC",
    targetScore: 10,
    pointsPerFood: 1,
    growthPerFood: 50,
    foodScale: 1.0,
    accentColor: "#78ffaf",
  },
  {
    index: 1,
    name: "TWIN GATES",
    tagline: "Goal 15 · 2 walls + 2 NPCs",
    targetScore: 15,
    pointsPerFood: 1,
    growthPerFood: 55,
    foodScale: 0.96,
    accentColor: "#5ad2ff",
  },
  {
    index: 2,
    name: "PILLARS",
    tagline: "Goal 25 · ×2 pts + 3 NPCs",
    targetScore: 25,
    pointsPerFood: 2,
    growthPerFood: 60,
    foodScale: 0.92,
    accentColor: "#d796ff",
  },
  {
    index: 3,
    name: "CROSS RUSH",
    tagline: "Goal 35 · ×3 pts + 4 NPCs",
    targetScore: 35,
    pointsPerFood: 3,
    growthPerFood: 66,
    foodScale: 0.86,
    accentColor: "#ff965f",
  },
];

export function buildLevelObstacles(levelIndex, left, top, right, bottom) {
  const pw = Math.max(1, right - left);
  const ph = Math.max(1, bottom - top);
  const rect = (nx1, ny1, nx2, ny2) => ({
    x1: Math.round(left + nx1 * pw),
    y1: Math.round(top + ny1 * ph),
    x2: Math.round(left + nx2 * pw),
    y2: Math.round(top + ny2 * ph),
  });

  const idx = ((levelIndex % LEVELS.length) + LEVELS.length) % LEVELS.length;
  if (idx === 0) return [];
  if (idx === 1) {
    return [
      rect(0.30, 0.16, 0.326, 0.56),
      rect(0.674, 0.44, 0.70, 0.84),
    ];
  }
  if (idx === 2) {
    return [
      rect(0.22, 0.22, 0.29, 0.35),
      rect(0.71, 0.22, 0.78, 0.35),
      rect(0.22, 0.65, 0.29, 0.78),
      rect(0.71, 0.65, 0.78, 0.78),
    ];
  }
  return [
    rect(0.487, 0.12, 0.513, 0.38),
    rect(0.487, 0.62, 0.513, 0.88),
    rect(0.24, 0.478, 0.40, 0.522),
    rect(0.60, 0.478, 0.76, 0.522),
  ];
}

export function buildLevelNpcs(levelIndex, left, top, right, bottom) {
  const pw = Math.max(1, right - left);
  const ph = Math.max(1, bottom - top);
  const pt = (nx, ny) => ({ x: left + nx * pw, y: top + ny * ph });

  const idx = ((levelIndex % LEVELS.length) + LEVELS.length) % LEVELS.length;
  if (idx === 0) {
    const p = pt(0.78, 0.50);
    return [{ id: 0, kind: "drone", name: "PATROL DRONE", x: p.x, y: p.y, vx: -62, vy: 28, radius: 20, color: "#ff9146" }];
  }
  if (idx === 1) {
    const p1 = pt(0.50, 0.28);
    const p2 = pt(0.84, 0.66);
    return [
      { id: 0, kind: "drone", name: "DRONE #1", x: p1.x, y: p1.y, vx: 0, vy: 78, radius: 20, color: "#ff9146" },
      { id: 1, kind: "drone", name: "DRONE #2", x: p2.x, y: p2.y, vx: -74, vy: 0, radius: 20, color: "#ff7d46" },
    ];
  }
  if (idx === 2) {
    const p1 = pt(0.50, 0.22);
    const p2 = pt(0.50, 0.80);
    const p3 = pt(0.84, 0.50);
    return [
      { id: 0, kind: "drone", name: "DRONE #1", x: p1.x, y: p1.y, vx: 95, vy: 0, radius: 20, color: "#ff9146" },
      { id: 1, kind: "drone", name: "DRONE #2", x: p2.x, y: p2.y, vx: -95, vy: 0, radius: 20, color: "#ff7d46" },
      { id: 2, kind: "rival", name: "RIVAL BUG", x: p3.x, y: p3.y, vx: -78, vy: 68, radius: 22, color: "#f54691" },
    ];
  }
  const p0 = pt(0.20, 0.24);
  const p1 = pt(0.80, 0.76);
  const p2 = pt(0.82, 0.22);
  const p3 = pt(0.20, 0.78);
  return [
    { id: 0, kind: "drone", name: "DRONE #1", x: p0.x, y: p0.y, vx: 112, vy: 0, radius: 19, color: "#ff9146" },
    { id: 1, kind: "drone", name: "DRONE #2", x: p1.x, y: p1.y, vx: -112, vy: 0, radius: 19, color: "#ff7d46" },
    { id: 2, kind: "drone", name: "DRONE #3", x: p2.x, y: p2.y, vx: 0, vy: 108, radius: 19, color: "#ff6e46" },
    { id: 3, kind: "rival", name: "RIVAL BUG", x: p3.x, y: p3.y, vx: 92, vy: -86, radius: 22, color: "#f54691" },
  ];
}

export function buildMission(step) {
  const cycle = step % 5;
  const tier = Math.floor(step / 5);
  if (cycle === 0) {
    const target = 3 + tier;
    return { kind: "eat", title: `Eat ${target} snacks`, target, reward: 3 + tier, progress: 0 };
  }
  if (cycle === 1) {
    const target = Math.min(4, 2 + tier);
    return { kind: "combo", title: `Hit ×${target} combo`, target, reward: 4 + tier, progress: 0 };
  }
  if (cycle === 2) {
    const target = 1 + Math.floor(tier / 2);
    return { kind: "special", title: `Grab ${target} Gold/Shield`, target, reward: 4 + tier * 2, progress: 0 };
  }
  if (cycle === 3) {
    const target = 280 + tier * 90;
    return { kind: "length", title: `Grow to ${target} len`, target, reward: 4 + tier * 2, progress: 0 };
  }
  const target = 8 + tier * 6;
  return { kind: "score", title: `Score +${target} pts`, target, reward: 5 + tier * 2, progress: 0 };
}
