import { SoundPlayer } from "./audio.js";
import { CHARACTERS, LEVELS } from "./config.js";
import { SnakeGame, mapActiveZone } from "./game.js";
import { WebHandTracker } from "./handTracker.js";

const $ = (id) => document.getElementById(id);

const stageWrap = $("stageWrap");
const canvas = $("gameCanvas");
const ctx = canvas.getContext("2d");
const videoEl = $("webcam");

const sound = new SoundPlayer(true);
let useCamera = false;
let handTracker = null;
let pointerPos = null;
let lastFrameTime = performance.now();
let smoothFps = 60;
let toastTimer = null;

function showToast(msg, durationMs = 2800) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), durationMs);
}

const game = new SnakeGame(sound, syncUI);
sound.enabled = !game.getSnapshot().muted;
game.loadDonutAsset("./assets/donut.png");

// Full-viewport dynamic canvas sizing (crisp HiDPI on portrait phones & desktops)
function syncCanvasResolution() {
  const rect = stageWrap.getBoundingClientRect();
  const w = Math.max(240, Math.round(rect.width));
  const h = Math.max(240, Math.round(rect.height));
  const dpr = Math.min(window.devicePixelRatio || 1, 2);

  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  game.resize(w, h);
}

const ro = new ResizeObserver(syncCanvasResolution);
ro.observe(stageWrap);
window.addEventListener("resize", syncCanvasResolution);
window.addEventListener("orientationchange", () => setTimeout(syncCanvasResolution, 120));
syncCanvasResolution();

function toCanvasCoords(clientX, clientY, isTouch = false) {
  const rect = canvas.getBoundingClientRect();
  // Lift touch target slightly upward so your finger doesn't hide the snake head
  const yOffset = isTouch ? -28 : 0;
  return {
    x: clientX - rect.left,
    y: clientY - rect.top + yOffset,
  };
}

canvas.addEventListener("pointermove", (e) => {
  if (!useCamera) {
    pointerPos = toCanvasCoords(e.clientX, e.clientY, e.pointerType === "touch");
  }
});

canvas.addEventListener("pointerdown", (e) => {
  sound.unlock();
  if (!useCamera) {
    pointerPos = toCanvasCoords(e.clientX, e.clientY, e.pointerType === "touch");
  }
});

canvas.addEventListener("pointerup", (e) => {
  if (!useCamera && e.pointerType === "touch") {
    // Pause anchor gently when lifting finger on mobile
    pointerPos = null;
  }
});

canvas.addEventListener("pointercancel", () => {
  if (!useCamera) pointerPos = null;
});

canvas.addEventListener("pointerleave", (e) => {
  if (!useCamera && e.pointerType !== "touch") pointerPos = null;
});

function renderLevelCards() {
  const grid = $("levelGrid");
  const snap = game.getSnapshot();
  grid.innerHTML = "";
  LEVELS.forEach((lv, i) => {
    const best = Number(snap.levelScores[i] || 0);
    const cleared = best >= lv.targetScore;
    const card = document.createElement("button");
    card.className = `select-card ${i === snap.levelIndex ? "active" : ""}`;
    card.style.setProperty("--accent", lv.accentColor);
    card.innerHTML = `
      <div class="card-title">[${i + 1}] ${lv.name}</div>
      <div class="card-desc">${lv.tagline}</div>
      <div class="card-meta">BEST: ${best}${cleared ? ' <span class="badge-clear">CLEARED!</span>' : ""}</div>
    `;
    card.addEventListener("click", () => {
      sound.unlock();
      game.selectLevel(i);
      showToast(`LV.${i + 1} ${lv.name}`);
    });
    grid.appendChild(card);
  });
}

function renderCharCards() {
  const grid = $("charGrid");
  const snap = game.getSnapshot();
  grid.innerHTML = "";
  CHARACTERS.forEach((ch, i) => {
    const card = document.createElement("button");
    card.className = `select-card ${i === snap.characterIndex ? "active" : ""}`;
    card.style.setProperty("--accent", ch.accentColor);
    card.innerHTML = `
      <div class="card-head-row">
        <div class="card-title">${ch.name}</div>
        <div class="snake-swatch" style="background: linear-gradient(90deg, ${ch.tailColor}, ${ch.headColor}); border-color: ${ch.outlineColor}">
          <span class="swatch-eye"></span>
        </div>
      </div>
      <div class="card-desc">${ch.perk}</div>
      <div class="card-meta">${i === snap.characterIndex ? "EQUIPPED" : "TAP TO EQUIP"}</div>
    `;
    card.addEventListener("click", () => {
      sound.unlock();
      game.selectCharacter(i);
      showToast(`Equipped ${ch.name}`);
    });
    grid.appendChild(card);
  });
}

function syncUI(snap) {
  $("hudScore").textContent = snap.score;
  $("hudBest").textContent = snap.highScore;
  $("btnLevels").textContent = `LV.${snap.levelIndex + 1} ${snap.level.name}`;
  $("btnLevels").style.borderColor = snap.level.accentColor;
  $("btnChars").textContent = `SKIN: ${snap.character.name}`;
  $("btnChars").style.borderColor = snap.character.accentColor;
  $("btnPause").innerHTML = snap.paused ? '▶ <span class="hide-xs">RESUME</span>' : '⏸ <span class="hide-xs">PAUSE</span>';
  $("btnSens").textContent = `SENS: ${snap.sensitivityLabel}`;
  $("btnSound").textContent = snap.muted ? "SFX: OFF" : "SFX: ON";

  const showPills = snap.overlayMode === "play";
  $("pillsRow").classList.toggle("hidden", !showPills);
  $("goalText").textContent = `GOAL: ${snap.score} / ${snap.level.targetScore}`;
  $("goalFill").style.width = `${Math.min(100, (snap.score / snap.level.targetScore) * 100)}%`;
  $("questText").textContent = `QUEST: ${snap.mission.title} (+${snap.mission.reward})`;
  $("questFill").style.width = `${Math.min(100, (snap.mission.progress / Math.max(1, snap.mission.target)) * 100)}%`;

  const overlays = {
    start: "overlayStart",
    pause: "overlayPause",
    levels: "overlayLevels",
    chars: "overlayChars",
    gameover: "overlayGameOver",
    victory: "overlayVictory",
  };
  for (const [mode, id] of Object.entries(overlays)) {
    $(id).classList.toggle("hidden", snap.overlayMode !== mode);
  }

  if (snap.overlayMode === "levels") renderLevelCards();
  if (snap.overlayMode === "chars") renderCharCards();

  if (snap.overlayMode === "gameover") {
    $("goCause").textContent = `CAUSE: ${snap.gameOverReason}`;
    $("goStats").textContent = `Score: ${snap.score} / ${snap.level.targetScore} · Best: ${snap.highScore}`;
    $("goRecord").classList.toggle("hidden", !snap.newRecord);
  }

  if (snap.overlayMode === "victory") {
    $("winSub").textContent = `LV.${snap.levelIndex + 1} ${snap.level.name} CLEARED!`;
    $("winStats").textContent = `Score: ${snap.score} · Best: ${snap.highScore} · Quests: ${snap.missionsCompleted}`;
    $("winRecord").classList.toggle("hidden", !snap.newRecord);
    $("btnNextLevel").classList.toggle("hidden", snap.levelIndex >= LEVELS.length - 1);
  }

  $("startLevelBadge").textContent = `LV.${snap.levelIndex + 1} ${snap.level.name} · Goal ${snap.level.targetScore}`;
  $("startSkinBadge").textContent = `SKIN: ${snap.character.name}`;
  $("btnToggleCam").textContent = useCamera ? "CAM: ON" : "CAM: OFF";
  $("btnSkeleton").classList.toggle("hidden", !useCamera);
  $("btnSkeleton").textContent = snap.showSkeleton ? "SKEL: ON" : "SKEL: OFF";

  // Recalculate canvas height after HUD row toggles
  requestAnimationFrame(syncCanvasResolution);
}

function stopCamera() {
  if (handTracker) {
    handTracker.stop();
    handTracker = null;
  }
  useCamera = false;
  syncUI(game.getSnapshot());
}

async function startWithCamera() {
  sound.unlock();
  const btn = $("btnStartCam");
  const status = $("startStatus");
  btn.disabled = true;
  status.classList.remove("hidden");
  status.textContent = "Starting camera & loading MediaPipe...";

  try {
    handTracker = new WebHandTracker();
    await handTracker.start(videoEl, (msg) => {
      status.textContent = msg;
    });
    useCamera = true;
    status.classList.add("hidden");
    game.reset();
    showToast("Camera ready! Raise your index finger.");
  } catch (err) {
    console.warn("Camera init failed:", err);
    stopCamera();
    status.textContent = `Camera unavailable (${err.message || "permission denied"}). Tap Touch / Mouse mode to play!`;
    showToast("Camera unavailable — try Touch / Mouse mode!", 4000);
  } finally {
    btn.disabled = false;
  }
}

function startWithMouse() {
  sound.unlock();
  stopCamera();
  $("startStatus").classList.add("hidden");
  game.reset();
  showToast("Slide your finger or mouse to steer!");
}

$("btnStartCam").addEventListener("click", startWithCamera);
$("btnStartMouse").addEventListener("click", startWithMouse);
$("btnLevels").addEventListener("click", () => game.setOverlay(game.overlayMode === "levels" ? "play" : "levels"));
$("btnChars").addEventListener("click", () => game.setOverlay(game.overlayMode === "chars" ? "play" : "chars"));
$("btnRestart").addEventListener("click", () => game.reset());
$("btnPause").addEventListener("click", () => game.togglePause());
$("btnSens").addEventListener("click", () => showToast(`Sensitivity: ${game.cycleSensitivity()}`));
$("btnSound").addEventListener("click", () => {
  const on = sound.toggle();
  game._persist();
  syncUI(game.getSnapshot());
  showToast(on ? "Sound ON" : "Sound OFF");
});
$("btnSkeleton").addEventListener("click", () => {
  game.showSkeleton = !game.showSkeleton;
  syncUI(game.getSnapshot());
});
$("btnToggleCam").addEventListener("click", () => {
  if (useCamera) {
    stopCamera();
    showToast("Switched to Touch / Mouse mode");
  } else {
    startWithCamera();
  }
});

$("btnCloseLevels").addEventListener("click", () =>
  game.setOverlay(game.gameOver ? "gameover" : game.won ? "victory" : game.paused ? "pause" : "play")
);
$("btnCloseChars").addEventListener("click", () =>
  game.setOverlay(game.gameOver ? "gameover" : game.won ? "victory" : game.paused ? "pause" : "play")
);
$("btnResume").addEventListener("click", () => game.togglePause());
$("btnPauseLevels").addEventListener("click", () => game.setOverlay("levels"));
$("btnPauseChars").addEventListener("click", () => game.setOverlay("chars"));
$("btnGoRestart").addEventListener("click", () => game.reset());
$("btnGoLevels").addEventListener("click", () => game.setOverlay("levels"));
$("btnGoChars").addEventListener("click", () => game.setOverlay("chars"));
$("btnNextLevel").addEventListener("click", () => game.nextLevel());
$("btnWinReplay").addEventListener("click", () => game.reset());
$("btnWinLevels").addEventListener("click", () => game.setOverlay("levels"));

window.addEventListener("keydown", (e) => {
  const k = e.key.toLowerCase();
  if ([" ", "arrowup", "arrowdown"].includes(k)) e.preventDefault();
  if (k === "r") {
    game.reset();
  } else if (k === "enter" && (game.gameOver || game.won)) {
    game.reset();
  } else if (k === "n" && game.won && game.levelIndex < LEVELS.length - 1) {
    game.nextLevel();
  } else if (k === "l") {
    if (game.overlayMode !== "start") game.setOverlay(game.overlayMode === "levels" ? "play" : "levels");
  } else if (k === "c") {
    if (game.overlayMode !== "start") game.setOverlay(game.overlayMode === "chars" ? "play" : "chars");
  } else if (k === "p" || k === " ") {
    game.togglePause();
  } else if (k === "s") {
    showToast(`Sensitivity: ${game.cycleSensitivity()}`);
  } else if (k === "g") {
    game.showSkeleton = !game.showSkeleton;
    syncUI(game.getSnapshot());
  } else if (k === "m") {
    const on = sound.toggle();
    game._persist();
    syncUI(game.getSnapshot());
    showToast(on ? "Sound ON" : "Sound OFF");
  } else if (k === "escape") {
    if (game.overlayMode === "levels" || game.overlayMode === "chars") {
      game.setOverlay(game.gameOver ? "gameover" : game.won ? "victory" : game.paused ? "pause" : "play");
    } else if (game.overlayMode === "play") {
      game.togglePause();
    }
  } else if (["1", "2", "3", "4"].includes(k)) {
    const idx = Number(k) - 1;
    if (game.overlayMode === "chars") game.selectCharacter(idx);
    else if (game.overlayMode !== "start") game.selectLevel(idx);
  }
});

function tick(now) {
  const dt = Math.max(0.001, (now - lastFrameTime) / 1000);
  lastFrameTime = now;
  smoothFps = smoothFps * 0.9 + (1 / dt) * 0.1;

  let target = null;
  let landmarks = null;

  if (useCamera && handTracker) {
    const res = handTracker.detect();
    landmarks = res.landmarks;
    if (res.tip) {
      target = mapActiveZone(res.tip.x, res.tip.y, game.sensitivity, game.width, game.height);
    }
  } else if (pointerPos) {
    target = pointerPos;
  }

  game.update(target, dt);
  game.render(ctx, videoEl, useCamera, landmarks);

  $("hudFps").textContent = `${Math.round(smoothFps)} FPS`;
  const comboWrap = $("comboBadge");
  if (game.comboCount >= 2 && game.comboTimer > 0 && !game.gameOver && !game.won) {
    comboWrap.classList.remove("hidden");
    $("comboLabel").textContent = `×${game.comboCount}`;
    $("comboFill").style.width = `${Math.min(100, (game.comboTimer / game.comboWindow) * 100)}%`;
  } else {
    comboWrap.classList.add("hidden");
  }

  requestAnimationFrame(tick);
}

syncUI(game.getSnapshot());
requestAnimationFrame(tick);
