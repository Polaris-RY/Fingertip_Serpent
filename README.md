# Fingertip Serpent 指尖灵蛇 🐍🍩

> No keyboard, just your finger. An arcade-style AI Snake game with MediaPipe hand tracking, NPC hazards, combo rewards, quests, and playable characters.

Based on **Python**, **OpenCV**, and **MediaPipe**, **Fingertip Serpent** lets you lead your snake in real time using your index finger in front of a webcam (or play with your mouse cursor anytime). Eat donuts to reach the level goal, dodge patrolling NPCs and barriers, chain combos, and clear all 4 stages!

## ✨ Features

* **Hand Gesture Control:** Tracks your index fingertip (landmark 8) in real time using MediaPipe Tasks (with `cvzone` fallback and Unicode Windows path support). Clean view by default — press `G` if you want to toggle the hand skeleton.
* **Mouse Fallback Mode:** Automatically falls back to mouse control when no webcam is available, or launch with `--mouse`.
* **Adaptive Tracking & Border Friendly:** Inner active-zone mapping lets you reach every corner without pushing your hand off-frame; speed-adaptive smoothing reduces jitter while keeping quick swipes snappy; a brief grace period prevents freezes on momentary border drops.
* **4 Playable Levels with Win Goals & NPCs:**
  * `[1] CLASSIC` — Goal 10 · 1 slow patrol drone
  * `[2] TWIN GATES` — Goal 15 · 2 glowing walls + 2 patrol drones
  * `[3] PILLARS` — Goal 25 · 4 pillars · `×2` pts + 3 NPCs (incl. rival bug)
  * `[4] CROSS RUSH` — Goal 35 · center cross maze · `×3` pts + 4 NPCs
* **4 Selectable Characters / Skins:**
  * `EMERALD` — Classic balanced feel
  * `SAKURA` — `+15%` snack pickup reach & rosy cheeks
  * `CYBER` — `+0.8s` combo window & neon visor
  * `SOLAR` — Dragon horns & extra spark bursts
* **Rewards & Rotating Quests:**
  * **Combo multiplier (`×2` – `×5`)** with shrinking timer bar
  * **Golden Donut** (timed, `×3` pts) & **Shield Orb** (absorbs 1 wall, tail, or NPC hit)
  * **Rotating mini-missions** (eat, combo, specials, length, score) with instant bonus rewards & confetti banners
* **Clear Win / Loss Feedback:**
  * **Victory screen (`YOU WIN!`)** with confetti rain, fanfare, and `NEXT LEVEL (N)` button
  * **Detailed Game Over cause** (`HIT PATROL DRONE!`, `HIT RIVAL BUG!`, `HIT BARRIER WALL!`, `BIT YOUR OWN TAIL!`) with flashing collision highlight
* **IME-Safe Controls & Clickable UI:** Physical key polling on Windows works even with Chinese IME enabled, plus clickable HUD/menu buttons (`LV.x`, `SKIN`, `RESTART`, `PAUSE`).
* **Persistence & Sound:** Saves overall best, per-level bests, and equipped skin in `high_score.json`. Non-blocking sound effects via stdlib `winsound` on Windows (`M` to mute).

---

## 🌐 Web Version (GitHub Pages)

The browser edition lives in `docs/` (zero build step, runs 100% client-side) and deploys automatically via [`.github/workflows/pages.yml`](.github/workflows/pages.yml):

* **Live URL (after enabling Pages):** `https://polaris-ry.github.io/Fingertip_Serpent/`
* **Stack migration:** JavaScript · `getUserMedia` · MediaPipe Web (`@mediapipe/tasks-vision`) · HTML5 Canvas 2D · `localStorage` · Web Audio API
* **Run locally:** `python -m http.server 8000 --directory docs` then open `http://localhost:8000`

---

## 🛠️ Tech Stack

* **Python 3.10+**
* **OpenCV (`opencv-python`)** — HD MJPG capture, ROI-blended rendering, UI & overlays
* **MediaPipe & cvzone** — Real-time hand landmark tracking
* **NumPy** — Sprite compositing & geometry math

---

## 🚀 Getting Started

### 1. Installation

```bash
git clone git@github.com:Polaris-RY/Fingertip_Serpent.git
cd Fingertip_Serpent
pip install -r requirements.txt
```

### 2. Running the Game

```bash
python main.py                  # Webcam hand tracking (auto-downloads hand_landmarker.task on first run)
python main.py --mouse          # Mouse control mode
python main.py --level 2        # Start directly on level 2
python main.py --camera 1       # Select another webcam index
python main.py --width 960 --height 540
python main.py --no-sound       # Start muted
```

---

## 🎮 Controls

| Key / Action | Effect |
| --- | --- |
| **Index Finger** (or Mouse) | Lead the snake |
| **R** / **Enter** (or click `RESTART`) | Restart round (IME-safe on Windows) |
| **N** (on Victory screen) | Next level |
| **L** / **1–4** (or click `LV.x`) | Open level select / jump to level 1–4 |
| **C** (or click `SKIN`) | Open character select |
| **P** / **Space** (or click `PAUSE`) | Pause / Resume |
| **S** | Cycle tracking sensitivity (`LOW` / `MED` / `HIGH`) |
| **G** | Toggle debug hand skeleton overlay |
| **M** | Toggle sound effects |
| **Q** / **Esc** | Close menu or quit |

---

## 📁 Project Structure

```text
.
├── main.py                           # Game engine, tracking, NPCs, levels, skins, UI & CLI
├── images__1_-removebg-preview.png   # Transparent donut sprite
├── requirements.txt                  # Python dependencies
├── tests/
│   └── test_game.py                  # Headless unit tests (21 tests)
└── README.md
```

---

## 🧪 Running Tests

```bash
pytest -v
```
