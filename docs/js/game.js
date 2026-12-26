import {
  BASE_HEIGHT,
  BASE_WIDTH,
  CHARACTERS,
  HAND_CONNECTIONS,
  LEVELS,
  PLAY_BOTTOM_PAD,
  PLAY_PADDING,
  PLAY_TOP_PAD,
  SENSITIVITY_PRESETS,
  buildLevelNpcs,
  buildLevelObstacles,
  buildMission,
} from "./config.js";

const STORAGE_KEY = "fingertip_serpent_profile_v1";

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function pointInRect(px, py, rect, pad = 0) {
  return (
    px >= rect.x1 - pad &&
    px <= rect.x2 + pad &&
    py >= rect.y1 - pad &&
    py <= rect.y2 + pad
  );
}

function pointToSegmentDist(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) return Math.hypot(px - x1, py - y1);
  const t = clamp(((px - x1) * dx + (py - y1) * dy) / lenSq, 0, 1);
  return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

function hexToRgb(hex) {
  const clean = hex.replace("#", "");
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ];
}

function lerpColor(hexA, hexB, t) {
  const [r1, g1, b1] = hexToRgb(hexA);
  const [r2, g2, b2] = hexToRgb(hexB);
  const r = Math.round(r1 + (r2 - r1) * t);
  const g = Math.round(g1 + (g2 - g1) * t);
  const b = Math.round(b1 + (b2 - b1) * t);
  return `rgb(${r}, ${g}, ${b})`;
}

export function loadProfile() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { highScore: 0, levelScores: {}, characterIndex: 0, sensitivityIndex: 1, muted: false };
    const data = JSON.parse(raw);
    return {
      highScore: Math.max(0, Number(data.highScore) || 0),
      levelScores: data.levelScores && typeof data.levelScores === "object" ? data.levelScores : {},
      characterIndex: clamp(Number(data.characterIndex) || 0, 0, CHARACTERS.length - 1),
      sensitivityIndex: clamp(
        data.sensitivityIndex === undefined ? 1 : Number(data.sensitivityIndex),
        0,
        SENSITIVITY_PRESETS.length - 1
      ),
      muted: Boolean(data.muted),
    };
  } catch {
    return { highScore: 0, levelScores: {}, characterIndex: 0, sensitivityIndex: 1, muted: false };
  }
}

export function saveProfile(profile) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(profile));
  } catch {
    // ignore storage quota / privacy errors
  }
}

export function mapActiveZone(normX, normY, preset, width = BASE_WIDTH, height = BASE_HEIGHT) {
  const denomX = Math.max(0.01, 1 - 2 * preset.marginX);
  const denomY = Math.max(0.01, 1 - 2 * preset.marginY);
  const tx = clamp((normX - preset.marginX) / denomX, 0, 1);
  const ty = clamp((normY - preset.marginY) / denomY, 0, 1);
  const pad = Math.max(16, Math.round(Math.min(width, height) * 0.04));
  return {
    x: pad + tx * Math.max(1, width - 2 * pad),
    y: pad + ty * Math.max(1, height - 2 * pad),
  };
}

function cropImageToCanvas(img) {
  const tmp = document.createElement("canvas");
  tmp.width = img.naturalWidth || img.width;
  tmp.height = img.naturalHeight || img.height;
  const tctx = tmp.getContext("2d");
  tctx.drawImage(img, 0, 0);
  const { data, width, height } = tctx.getImageData(0, 0, tmp.width, tmp.height);

  let minX = width;
  let minY = height;
  let maxX = -1;
  let maxY = -1;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (data[(y * width + x) * 4 + 3] > 10) {
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (maxX < minX || maxY < minY) return tmp;

  const cw = maxX - minX + 1;
  const ch = maxY - minY + 1;
  const out = document.createElement("canvas");
  out.width = cw;
  out.height = ch;
  out.getContext("2d").drawImage(tmp, minX, minY, cw, ch, 0, 0, cw, ch);
  return out;
}

function makeGoldenCanvas(baseCanvas) {
  const out = document.createElement("canvas");
  out.width = baseCanvas.width;
  out.height = baseCanvas.height;
  const ctx = out.getContext("2d");
  ctx.drawImage(baseCanvas, 0, 0);
  const imgData = ctx.getImageData(0, 0, out.width, out.height);
  const d = imgData.data;
  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] > 0) {
      d[i] = Math.min(255, d[i] * 1.05 + 85);
      d[i + 1] = Math.min(255, d[i + 1] * 0.92 + 65);
      d[i + 2] = Math.min(255, d[i + 2] * 0.25 + 30);
    }
  }
  ctx.putImageData(imgData, 0, 0);
  return out;
}

function makeFallbackDonut() {
  const size = 96;
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const ctx = c.getContext("2d");
  ctx.beginPath();
  ctx.arc(size / 2, size / 2, 40, 0, Math.PI * 2);
  ctx.fillStyle = "#eba85a";
  ctx.fill();
  ctx.beginPath();
  ctx.arc(size / 2, size / 2, 34, 0, Math.PI * 2);
  ctx.fillStyle = "#fa82b9";
  ctx.fill();
  ctx.globalCompositeOperation = "destination-out";
  ctx.beginPath();
  ctx.arc(size / 2, size / 2, 14, 0, Math.PI * 2);
  ctx.fill();
  ctx.globalCompositeOperation = "source-over";
  return c;
}

export class SnakeGame {
  constructor(sound, onStateChange) {
    this.sound = sound;
    this.onStateChange = onStateChange;
    this.width = BASE_WIDTH;
    this.height = BASE_HEIGHT;
    this.playPad = 20;
    this.playLeft = this.playPad;
    this.playRight = BASE_WIDTH - this.playPad;
    this.playTop = this.playPad;
    this.playBottom = BASE_HEIGHT - this.playPad;
    this.scaleFactor = 1;

    const profile = loadProfile();
    this.highScore = profile.highScore;
    this.levelScores = profile.levelScores;
    this.characterIndex = profile.characterIndex;
    this.sensitivityIndex = profile.sensitivityIndex;
    this.levelIndex = 0;

    this.donutCanvas = makeFallbackDonut();
    this.goldenCanvas = makeGoldenCanvas(this.donutCanvas);
    this.showSkeleton = false;
    this.elapsed = 0;

    this.collisionBuffer = 115;
    this.collisionDistance = 8;
    this.minStep = 3;
    this.initialLength = 150;
    this.handLostGrace = 0.30;

    this.overlayMode = "start"; // "start" | "play" | "pause" | "levels" | "chars" | "gameover" | "victory"
    this._applyLevelAssets();
    this.reset({ keepOverlay: true });
  }

  loadDonutAsset(src) {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      this.donutCanvas = cropImageToCanvas(img);
      this.goldenCanvas = makeGoldenCanvas(this.donutCanvas);
    };
    img.src = src;
  }

  get level() {
    return LEVELS[this.levelIndex];
  }

  get character() {
    return CHARACTERS[this.characterIndex];
  }

  get sensitivity() {
    return SENSITIVITY_PRESETS[this.sensitivityIndex];
  }

  get comboWindow() {
    return 4.2 + this.character.comboBonusSec;
  }

  _persist() {
    saveProfile({
      highScore: this.highScore,
      levelScores: this.levelScores,
      characterIndex: this.characterIndex,
      sensitivityIndex: this.sensitivityIndex,
      muted: !this.sound.enabled,
    });
  }

  resize(newWidth, newHeight) {
    const w = Math.max(240, Math.round(newWidth));
    const h = Math.max(240, Math.round(newHeight));
    if (w === this.width && h === this.height) return;
    const prevW = this.width;
    const prevH = this.height;
    const sx = w / prevW;
    const sy = h / prevH;

    this.width = w;
    this.height = h;
    // Scale sprites/hitboxes smoothly for portrait phones vs large desktops
    this.scaleFactor = clamp(Math.min(w, h) / 640, 0.58, 1.08);
    this.playPad = Math.max(14, Math.round(22 * this.scaleFactor));
    this.playLeft = this.playPad;
    this.playRight = Math.max(this.playLeft + 10, w - this.playPad);
    this.playTop = this.playPad;
    this.playBottom = Math.max(this.playTop + 10, h - this.playPad);

    this.initialLength = Math.round(150 * this.scaleFactor);
    this.collisionBuffer = Math.round(115 * this.scaleFactor);
    this.collisionDistance = Math.max(6, Math.round(8 * this.scaleFactor));
    this._applyLevelAssets();

    // Scale active entities proportionally so resizing doesn't teleport things offscreen
    this.foodPos = {
      x: clamp(Math.round(this.foodPos.x * sx), this.playLeft + this.foodSize / 2, this.playRight - this.foodSize / 2),
      y: clamp(Math.round(this.foodPos.y * sy), this.playTop + this.foodSize / 2, this.playBottom - this.foodSize / 2),
    };
    this.points = this.points.map((p) => ({
      x: clamp(p.x * sx, this.playLeft, this.playRight),
      y: clamp(p.y * sy, this.playTop, this.playBottom),
    }));
    if (this.previousHead) {
      this.previousHead = {
        x: clamp(this.previousHead.x * sx, this.playLeft, this.playRight),
        y: clamp(this.previousHead.y * sy, this.playTop, this.playBottom),
      };
    }
    if (this.smoothedHead) {
      this.smoothedHead = {
        x: clamp(this.smoothedHead.x * sx, this.playLeft, this.playRight),
        y: clamp(this.smoothedHead.y * sy, this.playTop, this.playBottom),
      };
    }
    this.npcs = buildLevelNpcs(this.levelIndex, this.playLeft, this.playTop, this.playRight, this.playBottom).map(
      (npc) => ({
        ...npc,
        radius: Math.max(13, Math.round(npc.radius * this.scaleFactor)),
        vx: npc.vx * Math.max(0.65, this.scaleFactor),
        vy: npc.vy * Math.max(0.65, this.scaleFactor),
      })
    );
  }

  _applyLevelAssets() {
    const cfg = this.level;
    const sf = this.scaleFactor || 1;
    this.foodSize = Math.max(36, Math.round(68 * cfg.foodScale * sf));
    this.growthPerFood = Math.round(cfg.growthPerFood * sf);
    this.eatDistance = this.foodSize * 0.62 + Math.round(16 * sf) + this.character.eatBonusRadius * sf;
    this.obstacles = buildLevelObstacles(
      this.levelIndex,
      this.playLeft,
      this.playTop,
      this.playRight,
      this.playBottom
    );
  }

  reset({ keepOverlay = false } = {}) {
    this.points = [];
    this.lengths = [];
    this.currentLength = 0;
    this.allowedLength = this.initialLength;
    this.previousHead = null;
    this.smoothedHead = null;
    this.handLostTimer = 0;
    this.spawnGrace = 1.2;

    this.score = 0;
    this.snacksEaten = 0;
    this.comboCount = 0;
    this.comboTimer = 0;
    this.shieldActive = false;
    this.shieldInvuln = 0;
    this.newRecord = false;
    this.won = false;
    this.gameOver = false;
    this.gameOverReason = "";
    this.deathPoint = null;
    this.deathObstacle = null;
    this.deathNpcId = null;
    this.deathSegmentIdx = null;
    this.paused = false;
    this.handDetected = false;
    this.direction = { x: 1, y: 0 };

    this.npcs = buildLevelNpcs(
      this.levelIndex,
      this.playLeft,
      this.playTop,
      this.playRight,
      this.playBottom
    ).map((npc) => ({
      ...npc,
      radius: Math.max(13, Math.round(npc.radius * this.scaleFactor)),
      vx: npc.vx * Math.max(0.65, this.scaleFactor),
      vy: npc.vy * Math.max(0.65, this.scaleFactor),
    }));

    this.missionStep = 0;
    this.missionsCompleted = 0;
    this.mission = buildMission(0);
    this.missionScoreBase = 0;
    this.missionBannerTimer = 0;
    this.missionBannerText = "";

    this.particles = [];
    this.popups = [];
    this.rings = [];

    this.foodType = "donut";
    this.foodTimer = 0;
    this.foodMaxTimer = 0;
    this.foodPos = this._pickFoodPosition();

    if (!keepOverlay) {
      this.overlayMode = "play";
    }
    this._emitState();
  }

  selectLevel(idx) {
    this.levelIndex = ((idx % LEVELS.length) + LEVELS.length) % LEVELS.length;
    this._applyLevelAssets();
    this.reset();
  }

  nextLevel() {
    this.selectLevel((this.levelIndex + 1) % LEVELS.length);
  }

  selectCharacter(idx) {
    this.characterIndex = ((idx % CHARACTERS.length) + CHARACTERS.length) % CHARACTERS.length;
    this._applyLevelAssets();
    this._persist();
    if (this.overlayMode === "chars") {
      this.overlayMode = this.gameOver ? "gameover" : this.won ? "victory" : this.paused ? "pause" : "play";
    }
    this._emitState();
  }

  cycleSensitivity() {
    this.sensitivityIndex = (this.sensitivityIndex + 1) % SENSITIVITY_PRESETS.length;
    this._persist();
    this._emitState();
    return this.sensitivity.label;
  }

  setOverlay(mode) {
    if (mode === "levels" || mode === "chars" || mode === "pause") {
      this.notifyHandLost();
    }
    this.paused = mode === "pause";
    this.overlayMode = mode;
    this._emitState();
  }

  togglePause() {
    if (this.overlayMode === "start" || this.gameOver || this.won) return;
    if (this.overlayMode === "pause") {
      this.paused = false;
      this.overlayMode = "play";
    } else {
      this.paused = true;
      this.overlayMode = "pause";
      this.notifyHandLost();
    }
    this._emitState();
  }

  notifyHandLost() {
    this.handDetected = false;
    this.previousHead = null;
    this.smoothedHead = null;
    this.handLostTimer = 0;
  }

  _emitState() {
    this.onStateChange?.(this.getSnapshot());
  }

  getSnapshot() {
    return {
      score: this.score,
      highScore: this.highScore,
      levelIndex: this.levelIndex,
      level: this.level,
      levelScores: this.levelScores,
      characterIndex: this.characterIndex,
      character: this.character,
      sensitivityLabel: this.sensitivity.label,
      comboCount: this.comboCount,
      comboRatio: this.comboWindow > 0 ? clamp(this.comboTimer / this.comboWindow, 0, 1) : 0,
      mission: { ...this.mission },
      missionsCompleted: this.missionsCompleted,
      overlayMode: this.overlayMode,
      gameOverReason: this.gameOverReason,
      newRecord: this.newRecord,
      won: this.won,
      gameOver: this.gameOver,
      paused: this.paused,
      muted: !this.sound.enabled,
      showSkeleton: this.showSkeleton,
    };
  }

  _pickFoodPosition() {
    const marginX = Math.max(this.playLeft + this.foodSize / 2 + 12, 42);
    const marginTop = Math.max(this.playTop + this.foodSize / 2 + 12, 42);
    const marginBottom = Math.max(this.playPad + this.foodSize / 2 + 12, 42);
    const minX = Math.min(marginX, this.width / 2);
    const maxX = Math.max(minX, this.width - marginX);
    const minY = Math.min(marginTop, this.height / 2);
    const maxY = Math.max(minY, this.height - marginBottom);

    const pad = this.foodSize * 0.62 + 18;
    let best = { x: this.width / 2, y: this.height / 2 };
    for (let i = 0; i < 80; i++) {
      const fx = Math.round(minX + Math.random() * (maxX - minX));
      const fy = Math.round(minY + Math.random() * (maxY - minY));
      if (this.obstacles.some((obs) => pointInRect(fx, fy, obs, pad))) continue;
      best = { x: fx, y: fy };
      if (this.points.length === 0) return best;
      const close = this.points.some((p, idx) => idx % 3 === 0 && Math.hypot(fx - p.x, fy - p.y) < 60);
      if (!close) return best;
    }
    return best;
  }

  _spawnNextFood() {
    const roll = Math.random();
    if (this.snacksEaten > 0 && (this.snacksEaten % 5 === 0 || roll < 0.25)) {
      if (!this.shieldActive && roll < 0.12) {
        this.foodType = "shield";
        this.foodMaxTimer = 8.0;
      } else {
        this.foodType = "golden";
        this.foodMaxTimer = 7.0;
      }
      this.foodTimer = this.foodMaxTimer;
    } else {
      this.foodType = "donut";
      this.foodMaxTimer = 0;
      this.foodTimer = 0;
    }
    this.foodPos = this._pickFoodPosition();
  }

  _awardPoints(amount) {
    this.score += amount;
    const prevLv = Number(this.levelScores[this.levelIndex] || 0);
    let changed = false;
    if (this.score > prevLv) {
      this.levelScores[this.levelIndex] = this.score;
      changed = true;
    }
    if (this.score > this.highScore) {
      this.highScore = this.score;
      this.newRecord = true;
      changed = true;
    }
    if (changed) this._persist();

    if (!this.won && this.score >= this.level.targetScore) {
      this.won = true;
      this.overlayMode = "victory";
      this._spawnConfetti();
      this.sound.playVictory();
    }
  }

  _spawnConfetti() {
    const colors = ["#5fffaf", "#50e1ff", "#ffc3f0", "#ffeb5f", "#ffffff"];
    for (let i = 0; i < 80; i++) {
      const life = 1.6 + Math.random() * 1.4;
      this.particles.push({
        x: 60 + Math.random() * (this.width - 120),
        y: 30 + Math.random() * 80,
        vx: (Math.random() - 0.5) * 320,
        vy: -40 + Math.random() * 260,
        color: colors[Math.floor(Math.random() * colors.length)],
        radius: 4 + Math.random() * 4,
        life,
        maxLife: life,
      });
    }
  }

  _spawnEffects(x, y, label, color, count = 18) {
    const palette = [color, "#ffe182", "#ffc3f0", "#78ff8c", "#ffffff"];
    const total = this.character.bonusSpark ? count + 8 : count;
    for (let i = 0; i < total; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 75 + Math.random() * 185;
      const life = 0.35 + Math.random() * 0.43;
      this.particles.push({
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        color: palette[Math.floor(Math.random() * palette.length)],
        radius: 3 + Math.random() * 4,
        life,
        maxLife: life,
      });
    }
    this.rings.push({ x, y, radius: 18, maxRadius: 84, color, life: 0.48, maxLife: 0.48 });
    this.popups.push({ x, y: y - 22, text: label, color, life: 0.9, maxLife: 0.9 });
  }

  _checkMissionProgress(event) {
    const m = this.mission;
    if (m.kind === "eat" && (event === "donut" || event === "golden" || event === "shield")) {
      m.progress += 1;
    } else if (m.kind === "special" && (event === "golden" || event === "shield")) {
      m.progress += 1;
    } else if (m.kind === "combo") {
      m.progress = Math.max(m.progress, this.comboCount);
    } else if (m.kind === "length") {
      m.progress = Math.max(m.progress, Math.round(this.currentLength));
    } else if (m.kind === "score") {
      m.progress = Math.max(m.progress, this.score - this.missionScoreBase);
    }

    if (m.progress >= m.target) {
      const reward = m.reward;
      this._awardPoints(reward);
      this.missionsCompleted += 1;
      this.missionBannerText = `QUEST CLEAR! +${reward}`;
      this.missionBannerTimer = 2.0;
      if (!this.won) this.sound.playMission();
      if (this.points.length) {
        const head = this.points[this.points.length - 1];
        this._spawnEffects(head.x, head.y, `QUEST +${reward}`, "#5fe1ff", 24);
      }
      this.missionStep += 1;
      this.mission = buildMission(this.missionStep);
      this.missionScoreBase = this.score;
    }
  }

  _eatFood() {
    const { x, y } = this.foodPos;
    const ftype = this.foodType;
    this.snacksEaten += 1;

    this.comboCount = this.comboTimer > 0 ? Math.min(5, this.comboCount + 1) : 1;
    this.comboTimer = this.comboWindow;

    const base = this.level.pointsPerFood;
    if (ftype === "golden") {
      const gain = base * 3 * this.comboCount;
      this.allowedLength += this.growthPerFood * 1.25;
      this._awardPoints(gain);
      this._spawnEffects(x, y, `+${gain} GOLD!`, "#ffe150", 26);
      if (!this.won) this.sound.playSpecial();
    } else if (ftype === "shield") {
      const gain = base * this.comboCount;
      this.shieldActive = true;
      this.allowedLength += this.growthPerFood * 0.8;
      this._awardPoints(gain);
      this._spawnEffects(x, y, `+${gain} SHIELD`, "#5febff", 22);
      if (!this.won) this.sound.playSpecial();
    } else {
      const gain = base * this.comboCount;
      this.allowedLength += this.growthPerFood;
      this._awardPoints(gain);
      const label = this.comboCount === 1 ? `+${gain}` : `+${gain} ×${this.comboCount}`;
      this._spawnEffects(x, y, label, this.character.accentColor, 18);
      if (!this.won) this.sound.playEat();
    }

    if (!this.won) {
      this._checkMissionProgress(ftype);
      this._spawnNextFood();
    }
    this._emitState();
  }

  _handleHit(reason, hx, hy, { obstacle = null, npc = null, segmentIdx = null } = {}) {
    if (this.shieldInvuln > 0) return;
    if (this.shieldActive) {
      this.shieldActive = false;
      this.shieldInvuln = 1.4;
      if (npc) {
        npc.vx = -npc.vx;
        npc.vy = -npc.vy;
      }
      this._spawnEffects(hx, hy, "SHIELD SAVED!", "#5febff", 24);
      this.sound.playShieldBreak();
      return;
    }
    this.gameOver = true;
    this.gameOverReason = reason;
    this.deathPoint = { x: hx, y: hy };
    this.deathObstacle = obstacle;
    this.deathNpcId = npc ? npc.id : null;
    this.deathSegmentIdx = segmentIdx;
    this.overlayMode = "gameover";
    this.sound.playGameOver();
    this._emitState();
  }

  _updateNpcs(dt) {
    for (const npc of this.npcs) {
      let nx = npc.x + npc.vx * dt;
      let ny = npc.y + npc.vy * dt;
      const r = npc.radius;

      if (nx - r < this.playLeft) {
        nx = this.playLeft + r;
        npc.vx = Math.abs(npc.vx);
      } else if (nx + r > this.playRight) {
        nx = this.playRight - r;
        npc.vx = -Math.abs(npc.vx);
      }

      if (ny - r < this.playTop) {
        ny = this.playTop + r;
        npc.vy = Math.abs(npc.vy);
      } else if (ny + r > this.playBottom) {
        ny = this.playBottom - r;
        npc.vy = -Math.abs(npc.vy);
      }

      for (const obs of this.obstacles) {
        if (pointInRect(nx, ny, obs, r)) {
          const cx = (obs.x1 + obs.x2) / 2;
          const cy = (obs.y1 + obs.y2) / 2;
          const hw = Math.max(1, (obs.x2 - obs.x1) / 2);
          const hh = Math.max(1, (obs.y2 - obs.y1) / 2);
          if (Math.abs(npc.x - cx) / hw > Math.abs(npc.y - cy) / hh) {
            npc.vx = -npc.vx;
            nx = npc.x + npc.vx * dt;
          } else {
            npc.vy = -npc.vy;
            ny = npc.y + npc.vy * dt;
          }
          break;
        }
      }

      npc.x = nx;
      npc.y = ny;
    }
  }

  _updateEffects(dt) {
    this.particles = this.particles.filter((p) => {
      p.life -= dt;
      if (p.life <= 0) return false;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      const drag = this.won ? 0.96 : 0.93;
      p.vx *= drag;
      p.vy *= drag;
      return true;
    });

    this.rings = this.rings.filter((r) => {
      r.life -= dt;
      if (r.life <= 0) return false;
      r.radius = 18 + (r.maxRadius - 18) * (1 - r.life / r.maxLife);
      return true;
    });

    this.popups = this.popups.filter((pop) => {
      pop.life -= dt;
      if (pop.life <= 0) return false;
      pop.y -= 48 * dt;
      return true;
    });

    if (this.missionBannerTimer > 0) {
      this.missionBannerTimer = Math.max(0, this.missionBannerTimer - dt);
    }
  }

  _trimTail() {
    while (this.currentLength > this.allowedLength && this.lengths.length > 0) {
      this.currentLength -= this.lengths.shift();
      this.points.shift();
    }
  }

  _findSelfCollision(hx, hy) {
    if (this.points.length < 10) return null;
    let acc = 0;
    let cutoff = this.lengths.length - 1;
    while (cutoff >= 0 && acc < this.collisionBuffer) {
      acc += this.lengths[cutoff];
      cutoff -= 1;
    }
    if (cutoff < 1) return null;
    for (let i = 0; i < cutoff; i++) {
      const a = this.points[i];
      const b = this.points[i + 1];
      if (pointToSegmentDist(hx, hy, a.x, a.y, b.x, b.y) <= this.collisionDistance) {
        return i;
      }
    }
    return null;
  }

  _findHitNpc(hx, hy, headRadius = 11) {
    for (const npc of this.npcs) {
      if (Math.hypot(hx - npc.x, hy - npc.y) <= npc.radius + headRadius) {
        return npc;
      }
    }
    return null;
  }

  update(targetHead, rawDt) {
    const dt = clamp(rawDt, 0, 0.2);
    this.elapsed += dt;
    this._updateEffects(dt);

    if (this.overlayMode !== "play" || this.paused || this.gameOver || this.won) {
      return;
    }

    this._updateNpcs(dt);

    if (this.comboTimer > 0) {
      this.comboTimer = Math.max(0, this.comboTimer - dt);
      if (this.comboTimer === 0) {
        this.comboCount = 0;
      }
    }

    if (this.shieldInvuln > 0) {
      this.shieldInvuln = Math.max(0, this.shieldInvuln - dt);
    }

    if (this.foodMaxTimer > 0) {
      this.foodTimer -= dt;
      if (this.foodTimer <= 0) {
        this.foodType = "donut";
        this.foodMaxTimer = 0;
        this.foodTimer = 0;
        this.foodPos = this._pickFoodPosition();
      }
    }

    if (!targetHead) {
      this.handLostTimer += dt;
      if (this.handLostTimer >= this.handLostGrace) {
        this.notifyHandLost();
      }
      if (this.points.length && this.spawnGrace <= 0) {
        const h = this.points[this.points.length - 1];
        const npc = this._findHitNpc(h.x, h.y);
        if (npc) this._handleHit(`HIT ${npc.name}!`, h.x, h.y, { npc });
      }
      return;
    }

    this.handLostTimer = 0;
    this.handDetected = true;
    if (this.spawnGrace > 0) {
      this.spawnGrace = Math.max(0, this.spawnGrace - dt);
    }

    const tx = clamp(targetHead.x, this.playLeft, this.playRight);
    const ty = clamp(targetHead.y, this.playTop, this.playBottom);

    let cx = tx;
    let cy = ty;
    if (this.smoothedHead) {
      const s = this.smoothedHead;
      const distSpeed = Math.hypot(tx - s.x, ty - s.y);
      const t = clamp((distSpeed - 4) / 60, 0, 1);
      const alpha = this.sensitivity.minAlpha + (this.sensitivity.maxAlpha - this.sensitivity.minAlpha) * t;
      cx = s.x * (1 - alpha) + tx * alpha;
      cy = s.y * (1 - alpha) + ty * alpha;
    }
    this.smoothedHead = { x: cx, y: cy };

    if (!this.previousHead) {
      this.previousHead = { x: cx, y: cy };
      if (this.points.length === 0) this.points.push({ x: cx, y: cy });
      return;
    }

    const prev = this.previousHead;
    const dist = Math.hypot(cx - prev.x, cy - prev.y);
    if (dist >= this.minStep) {
      this.direction = { x: (cx - prev.x) / dist, y: (cy - prev.y) / dist };
      this.points.push({ x: cx, y: cy });
      this.lengths.push(dist);
      this.currentLength += dist;
      this.previousHead = { x: cx, y: cy };
      this._trimTail();

      if (pointToSegmentDist(this.foodPos.x, this.foodPos.y, prev.x, prev.y, cx, cy) <= this.eatDistance) {
        this._eatFood();
        if (this.won) return;
      } else if (this.mission.kind === "length") {
        this._checkMissionProgress("tick");
      }
    }

    if (this.spawnGrace > 0) return;

    const head = this.points[this.points.length - 1] || { x: cx, y: cy };

    const hitNpc = this._findHitNpc(head.x, head.y);
    if (hitNpc) {
      this._handleHit(`HIT ${hitNpc.name}!`, head.x, head.y, { npc: hitNpc });
      return;
    }

    const hitObs = this.obstacles.find((obs) => pointInRect(head.x, head.y, obs, 9));
    if (hitObs) {
      this._handleHit("HIT BARRIER WALL!", head.x, head.y, { obstacle: hitObs });
      return;
    }

    const segIdx = this._findSelfCollision(head.x, head.y);
    if (segIdx !== null) {
      this._handleHit("BIT YOUR OWN TAIL!", head.x, head.y, { segmentIdx: segIdx });
    }
  }

  render(ctx, videoEl, useCamera, landmarks) {
    // 1. Background: mirrored HD camera feed or sleek slate grid
    if (useCamera && videoEl && videoEl.readyState >= 2) {
      const vw = videoEl.videoWidth || BASE_WIDTH;
      const vh = videoEl.videoHeight || BASE_HEIGHT;
      const scale = Math.max(this.width / vw, this.height / vh);
      const dw = vw * scale;
      const dh = vh * scale;
      const dx = (this.width - dw) / 2;
      const dy = (this.height - dh) / 2;

      ctx.save();
      ctx.translate(this.width, 0);
      ctx.scale(-1, 1);
      ctx.drawImage(videoEl, dx, dy, dw, dh);
      ctx.restore();

      // Subtle vignette so neon game elements pop over bright webcams
      ctx.fillStyle = "rgba(12, 16, 26, 0.22)";
      ctx.fillRect(0, 0, this.width, this.height);
    } else {
      ctx.fillStyle = "#181c24";
      ctx.fillRect(0, 0, this.width, this.height);
      ctx.strokeStyle = "#222834";
      ctx.lineWidth = 1;
      const step = 48;
      ctx.beginPath();
      for (let x = 0; x <= this.width; x += step) {
        ctx.moveTo(x, 0);
        ctx.lineTo(x, this.height);
      }
      for (let y = 0; y <= this.height; y += step) {
        ctx.moveTo(0, y);
        ctx.lineTo(this.width, y);
      }
      ctx.stroke();
    }

    // Optional debug skeleton (off by default!)
    if (this.showSkeleton && landmarks) {
      ctx.strokeStyle = "rgba(120, 210, 235, 0.85)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      for (const [a, b] of HAND_CONNECTIONS) {
        if (landmarks[a] && landmarks[b]) {
          ctx.moveTo(landmarks[a].x * this.width, landmarks[a].y * this.height);
          ctx.lineTo(landmarks[b].x * this.width, landmarks[b].y * this.height);
        }
      }
      ctx.stroke();
      for (let i = 0; i < landmarks.length; i++) {
        ctx.beginPath();
        ctx.arc(landmarks[i].x * this.width, landmarks[i].y * this.height, i === 8 ? 6 : 3, 0, Math.PI * 2);
        ctx.fillStyle = i === 8 ? "#78ffaf" : "#ffffff";
        ctx.fill();
      }
    }

    this._drawPlayfieldCorners(ctx);
    this._drawObstacles(ctx);
    this._drawFood(ctx);
    this._drawNpcs(ctx);
    this._drawSnake(ctx);
    this._drawCrashMarker(ctx);
    this._drawEffects(ctx);
  }

  _drawPlayfieldCorners(ctx) {
    const x1 = this.playLeft - 10;
    const y1 = this.playTop - 10;
    const x2 = this.playRight + 10;
    const y2 = this.playBottom + 10;
    const seg = 24;
    ctx.strokeStyle = this.handDetected ? this.character.accentColor : "rgba(140, 165, 195, 0.65)";
    ctx.lineWidth = 2.5;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(x1, y1 + seg); ctx.lineTo(x1, y1); ctx.lineTo(x1 + seg, y1);
    ctx.moveTo(x2 - seg, y1); ctx.lineTo(x2, y1); ctx.lineTo(x2, y1 + seg);
    ctx.moveTo(x1, y2 - seg); ctx.lineTo(x1, y2); ctx.lineTo(x1 + seg, y2);
    ctx.moveTo(x2 - seg, y2); ctx.lineTo(x2, y2); ctx.lineTo(x2, y2 - seg);
    ctx.stroke();
  }

  _drawObstacles(ctx) {
    for (const obs of this.obstacles) {
      const isHit = this.gameOver && this.deathObstacle === obs;
      const w = obs.x2 - obs.x1;
      const h = obs.y2 - obs.y1;
      ctx.fillStyle = isHit ? "rgba(90, 24, 40, 0.85)" : "rgba(24, 26, 36, 0.78)";
      ctx.fillRect(obs.x1, obs.y1, w, h);
      ctx.strokeStyle = isHit ? "#ff3c3c" : this.level.accentColor;
      ctx.lineWidth = isHit ? 5 : 3;
      ctx.strokeRect(obs.x1, obs.y1, w, h);
    }
  }

  _drawFood(ctx) {
    if (this.won) return;
    const { x, y } = this.foodPos;
    const bob = Math.sin(this.elapsed * 4.2) * 5;
    const cy = y + bob;
    const r = this.foodSize / 2;

    // Ground shadow
    ctx.save();
    ctx.fillStyle = "rgba(0, 0, 0, 0.34)";
    ctx.beginPath();
    ctx.ellipse(x, y + r - 3, r * 0.72, Math.max(5, r * 0.22), 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // Countdown arc for timed special items
    if (this.foodMaxTimer > 0) {
      const ratio = clamp(this.foodTimer / this.foodMaxTimer, 0, 1);
      ctx.strokeStyle = this.foodType === "golden" ? "#ffe150" : "#5febff";
      ctx.lineWidth = 3.5;
      ctx.beginPath();
      ctx.arc(x, cy, r + 12, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * ratio);
      ctx.stroke();
    }

    if (this.foodType === "shield") {
      const pulse = Math.sin(this.elapsed * 6) * 3;
      ctx.strokeStyle = "#5febff";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(x, cy, 24 + pulse, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = "#2db9dc";
      ctx.beginPath();
      ctx.arc(x, cy, 19, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#b0f8ff";
      ctx.beginPath();
      ctx.arc(x, cy, 13, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.moveTo(x, cy - 11);
      ctx.lineTo(x + 9, cy);
      ctx.lineTo(x, cy + 11);
      ctx.lineTo(x - 9, cy);
      ctx.closePath();
      ctx.fill();
      return;
    }

    const auraColor = this.foodType === "golden" ? "rgba(255, 220, 70, 0.85)" : "rgba(240, 145, 205, 0.7)";
    const pulse = Math.sin(this.elapsed * (this.foodType === "golden" ? 7 : 4)) * 3;
    ctx.strokeStyle = auraColor;
    ctx.lineWidth = this.foodType === "golden" ? 2.5 : 1.5;
    ctx.beginPath();
    ctx.arc(x, cy, r + 5 + pulse, 0, Math.PI * 2);
    ctx.stroke();

    const sprite = this.foodType === "golden" ? this.goldenCanvas : this.donutCanvas;
    const scale = this.foodSize / Math.max(sprite.width, sprite.height);
    const dw = sprite.width * scale;
    const dh = sprite.height * scale;
    ctx.drawImage(sprite, x - dw / 2, cy - dh / 2, dw, dh);
  }

  _drawNpcs(ctx) {
    for (const npc of this.npcs) {
      const isHit = this.gameOver && this.deathNpcId === npc.id;
      const spd = Math.hypot(npc.vx, npc.vy) || 1;
      const dx = npc.vx / spd;
      const dy = npc.vy / spd;
      const px = -dy;
      const py = dx;
      const r = npc.radius;

      // Warning halo
      const pulse = Math.sin(this.elapsed * 7 + npc.id) * 3;
      ctx.strokeStyle = isHit ? "#ff3b3b" : "rgba(255, 95, 70, 0.8)";
      ctx.lineWidth = isHit ? 4 : 1.5;
      ctx.beginPath();
      ctx.arc(npc.x, npc.y, r + 7 + pulse, 0, Math.PI * 2);
      ctx.stroke();

      // Animated legs
      const wiggle = Math.sin(this.elapsed * 14 + npc.id) * 3;
      for (const side of [-1, 1]) {
        for (const back of [-0.35, 0.25]) {
          const bx = npc.x - dx * r * back + px * side * (r - 2);
          const by = npc.y - dy * r * back + py * side * (r - 2);
          const tx = bx + px * side * 7 + dx * wiggle * side;
          const ty = by + py * side * 7 + dy * wiggle * side;
          ctx.strokeStyle = "#1c1828";
          ctx.lineWidth = 4.5;
          ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(tx, ty); ctx.stroke();
          ctx.strokeStyle = npc.color;
          ctx.lineWidth = 2;
          ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(tx, ty); ctx.stroke();
        }
      }

      // Body
      ctx.fillStyle = "#1e121e";
      ctx.beginPath();
      ctx.arc(npc.x, npc.y, r + 2.5, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = isHit ? "#ff3c3c" : npc.color;
      ctx.beginPath();
      ctx.arc(npc.x, npc.y, r - 0.5, 0, Math.PI * 2);
      ctx.fill();

      // Eyes
      for (const side of [-1, 1]) {
        const ex = npc.x + dx * 6 + px * side * 7;
        const ey = npc.y + dy * 6 + py * side * 7;
        ctx.fillStyle = "#ffffff";
        ctx.beginPath(); ctx.arc(ex, ey, 4, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#140f14";
        ctx.beginPath(); ctx.arc(ex + dx * 1.5, ey + dy * 1.5, 2, 0, Math.PI * 2); ctx.fill();
      }

      // Label
      ctx.font = "600 10px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.fillStyle = "rgba(255, 200, 185, 0.9)";
      ctx.fillText(npc.kind === "drone" ? "NPC" : "RIVAL", npc.x, npc.y - r - 9);
    }
  }

  _drawSnake(ctx) {
    const n = this.points.length;
    if (n === 0) return;
    const ch = this.character;
    const sf = this.scaleFactor || 1;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    if (n >= 2) {
      // Outline
      for (let i = 0; i < n - 1; i++) {
        const t = i / Math.max(1, n - 1);
        ctx.strokeStyle = ch.outlineColor;
        ctx.lineWidth = (17 + 12 * t) * sf;
        ctx.beginPath();
        ctx.moveTo(this.points[i].x, this.points[i].y);
        ctx.lineTo(this.points[i + 1].x, this.points[i + 1].y);
        ctx.stroke();
      }
      // Body gradient
      for (let i = 0; i < n - 1; i++) {
        const t = i / Math.max(1, n - 1);
        const hitSeg = this.gameOver && this.deathSegmentIdx !== null && Math.abs(i - this.deathSegmentIdx) <= 1;
        ctx.strokeStyle = hitSeg ? "#ff3c3c" : lerpColor(ch.tailColor, ch.headColor, t);
        ctx.lineWidth = (10 + 12 * t) * sf;
        ctx.beginPath();
        ctx.moveTo(this.points[i].x, this.points[i].y);
        ctx.lineTo(this.points[i + 1].x, this.points[i + 1].y);
        ctx.stroke();
      }
      // Glossy spine
      ctx.strokeStyle = ch.spineColor;
      ctx.lineWidth = Math.max(1.4, 2.2 * sf);
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const pt = this.points[i];
        if (i === 0) ctx.moveTo(pt.x, pt.y - 3 * sf);
        else ctx.lineTo(pt.x, pt.y - 3 * sf);
      }
      ctx.stroke();
    }

    const head = this.points[n - 1];
    const { x: dx, y: dy } = this.direction;
    const px = -dy;
    const py = dx;

    // Shield bubble
    if (this.shieldActive || (this.shieldInvuln > 0 && Math.floor(this.elapsed * 14) % 2 === 0)) {
      const pulse = Math.sin(this.elapsed * 8) * 2 * sf;
      ctx.strokeStyle = "#5febff";
      ctx.lineWidth = Math.max(2, 3 * sf);
      ctx.beginPath();
      ctx.arc(head.x, head.y, 26 * sf + pulse, 0, Math.PI * 2);
      ctx.stroke();
    }

    // Solar dragon horns
    if (ch.id === "solar") {
      for (const side of [-1, 1]) {
        const bx = head.x - dx * 4 * sf + px * side * 12 * sf;
        const by = head.y - dy * 4 * sf + py * side * 12 * sf;
        const tx = head.x - dx * 19 * sf + px * side * 18 * sf;
        const ty = head.y - dy * 19 * sf + py * side * 18 * sf;
        ctx.strokeStyle = "#f0462d";
        ctx.lineWidth = 5 * sf;
        ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(tx, ty); ctx.stroke();
        ctx.strokeStyle = "#ffe66e";
        ctx.lineWidth = 2 * sf;
        ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(tx, ty); ctx.stroke();
      }
    }

    // Forked tongue
    if (!this.gameOver && Math.sin(this.elapsed * 10) > 0.35) {
      const tx1 = head.x + dx * 15 * sf;
      const ty1 = head.y + dy * 15 * sf;
      const tx2 = head.x + dx * 27 * sf;
      const ty2 = head.y + dy * 27 * sf;
      ctx.strokeStyle = "#f53c3c";
      ctx.lineWidth = Math.max(1.5, 2.2 * sf);
      ctx.beginPath();
      ctx.moveTo(tx1, ty1); ctx.lineTo(tx2, ty2);
      ctx.moveTo(tx2, ty2); ctx.lineTo(tx2 + (dx + px * 0.6) * 6 * sf, ty2 + (dy + py * 0.6) * 6 * sf);
      ctx.moveTo(tx2, ty2); ctx.lineTo(tx2 + (dx - px * 0.6) * 6 * sf, ty2 + (dy - py * 0.6) * 6 * sf);
      ctx.stroke();
    }

    // Head
    ctx.fillStyle = ch.outlineColor;
    ctx.beginPath(); ctx.arc(head.x, head.y, 18 * sf, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = this.gameOver ? "#ff5041" : ch.headColor;
    ctx.beginPath(); ctx.arc(head.x, head.y, 15 * sf, 0, Math.PI * 2); ctx.fill();

    // Rosy cheeks for Sakura
    if (ch.id === "sakura") {
      ctx.fillStyle = "#ff7391";
      for (const side of [-1, 1]) {
        ctx.beginPath();
        ctx.arc(head.x + dx * 2 * sf + px * side * 11 * sf, head.y + dy * 2 * sf + py * side * 11 * sf, 3.2 * sf, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Eyes / visor
    if (ch.id === "cyber") {
      const p1x = head.x + dx * 6 * sf + px * 10 * sf;
      const p1y = head.y + dy * 6 * sf + py * 10 * sf;
      const p2x = head.x + dx * 6 * sf - px * 10 * sf;
      const p2y = head.y + dy * 6 * sf - py * 10 * sf;
      ctx.strokeStyle = "#321428";
      ctx.lineWidth = 8 * sf;
      ctx.beginPath(); ctx.moveTo(p1x, p1y); ctx.lineTo(p2x, p2y); ctx.stroke();
      ctx.strokeStyle = "#78f0ff";
      ctx.lineWidth = 4 * sf;
      ctx.beginPath(); ctx.moveTo(p1x, p1y); ctx.lineTo(p2x, p2y); ctx.stroke();
    } else {
      for (const side of [-1, 1]) {
        const ex = head.x + dx * 5 * sf + px * side * 7 * sf;
        const ey = head.y + dy * 5 * sf + py * side * 7 * sf;
        ctx.fillStyle = "#ffffff";
        ctx.beginPath(); ctx.arc(ex, ey, 5 * sf, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#141414";
        ctx.beginPath(); ctx.arc(ex + dx * 1.5 * sf, ey + dy * 1.5 * sf, 2.2 * sf, 0, Math.PI * 2); ctx.fill();
      }
    }
  }

  _drawCrashMarker(ctx) {
    if (!this.gameOver || !this.deathPoint) return;
    const { x, y } = this.deathPoint;
    const pulse = Math.sin(this.elapsed * 10) * 5;
    ctx.strokeStyle = "#ff3c3c";
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.arc(x, y, 30 + pulse, 0, Math.PI * 2);
    ctx.stroke();

    ctx.lineWidth = 4.5;
    ctx.beginPath();
    ctx.moveTo(x - 13, y - 13); ctx.lineTo(x + 13, y + 13);
    ctx.moveTo(x + 13, y - 13); ctx.lineTo(x - 13, y + 13);
    ctx.stroke();
  }

  _drawEffects(ctx) {
    for (const r of this.rings) {
      const alpha = clamp(r.life / r.maxLife, 0, 1);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = r.color;
      ctx.lineWidth = Math.max(1, 3.5 * alpha);
      ctx.beginPath();
      ctx.arc(r.x, r.y, r.radius, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    for (const p of this.particles) {
      const alpha = clamp(p.life / p.maxLife, 0, 1);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(p.x, p.y, Math.max(1.5, p.radius * alpha), 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    ctx.textAlign = "center";
    ctx.font = "800 24px system-ui, sans-serif";
    for (const pop of this.popups) {
      const alpha = clamp(pop.life / pop.maxLife, 0, 1);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.lineWidth = 4;
      ctx.strokeStyle = "rgba(15, 18, 25, 0.9)";
      ctx.strokeText(pop.text, pop.x, pop.y);
      ctx.fillStyle = pop.color;
      ctx.fillText(pop.text, pop.x, pop.y);
      ctx.restore();
    }

    if (this.missionBannerTimer > 0 && !this.gameOver && !this.won) {
      ctx.save();
      const fontSize = Math.max(18, Math.round(26 * this.scaleFactor));
      ctx.font = `800 ${fontSize}px system-ui, sans-serif`;
      const tw = ctx.measureText(this.missionBannerText).width;
      const bx = this.width / 2 - tw / 2 - 20;
      const by = this.playTop + 16;
      ctx.fillStyle = "rgba(22, 32, 42, 0.88)";
      ctx.strokeStyle = "#5fe1ff";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(bx, by, tw + 40, fontSize + 20, 12);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#5febff";
      ctx.textAlign = "center";
      ctx.fillText(this.missionBannerText, this.width / 2, by + fontSize + 4);
      ctx.restore();
    }
  }
}
