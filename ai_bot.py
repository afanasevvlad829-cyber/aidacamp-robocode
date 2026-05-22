#!/usr/bin/env python3
"""
AI Bot for Robocode Tank Royale.
Queries an OpenRouter model every 20 ticks for a combat strategy.
Between queries the last received strategy continues to be applied.

Environment variables:
  MODEL          - OpenRouter model ID (e.g. openai/gpt-4o-mini)
  BOT_NAME       - display name shown in arena (e.g. GPT-4o)
  TRAINING_LEVEL - kept for compatibility, not used
"""
import json
import math
import os
import threading
import requests

from robocode_tank_royale.bot_api import Bot, BotInfo
from robocode_tank_royale.bot_api.events import (
    ScannedBotEvent,
    HitByBulletEvent,
    HitWallEvent,
)

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_API_KEY = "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"

MODEL = os.environ.get("MODEL", "openai/gpt-4o-mini")
BOT_NAME = os.environ.get("BOT_NAME", "AI-Bot")

AI_QUERY_INTERVAL = 20  # ticks between AI requests

SYSTEM_PROMPT = (
    "You are a battle tank in Robocode Tank Royale. "
    "Respond ONLY with JSON, no markdown. "
    "Arena: 800x600. Your tank: size 36x36. Bullet speed: 20-3*power pixels/tick. "
    "Maximize survival and kill enemy. If no enemy detected, sweep radar (radar_turn: 45). "
    "If enemy detected, aim gun and fire. Dodge by zig-zagging. Stay away from walls."
)

# Default strategy applied before the first AI response arrives
DEFAULT_STRATEGY = {
    "forward": 50,
    "turn": 0,
    "gun_turn": 0,
    "fire": 0,
    "radar_turn": 45,
}


def query_openrouter(state: dict) -> dict | None:
    """Send current game state to OpenRouter and return parsed strategy dict.
    Returns None on any error so the caller keeps the last strategy."""
    user_message = json.dumps(state, separators=(",", ":"))
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.3,
        "max_tokens": 128,
    }
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://aidacamp.ru",
        "X-Title": f"Robocode {BOT_NAME}",
    }
    try:
        resp = requests.post(
            OPENROUTER_API_URL,
            json=payload,
            headers=headers,
            timeout=10,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"].strip()
        # Strip any accidental markdown fences the model may add
        if content.startswith("```"):
            parts = content.split("```")
            # parts[1] is the block content (possibly prefixed with "json\n")
            block = parts[1]
            if block.startswith("json"):
                block = block[4:]
            content = block.strip()
        strategy = json.loads(content)
        return strategy
    except Exception as exc:
        print(f"[AI] query failed ({type(exc).__name__}: {exc}), keeping last strategy")
        return None


class AIBot(Bot):
    def __init__(self, bot_info: BotInfo, server_url: str):
        super().__init__(bot_info=bot_info, server_url=server_url)
        self._tick = 0
        self._strategy = dict(DEFAULT_STRATEGY)
        self._strategy_lock = threading.Lock()
        self._ai_running = False

        # Last known enemy state
        self._enemy_x: float | None = None
        self._enemy_y: float | None = None
        self._enemy_energy: float | None = None
        self._enemy_distance: float | None = None
        self._enemy_scan_tick: int = -999  # tick when enemy was last scanned

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _current_state(self) -> dict:
        """Build the state dict to send to the AI."""
        enemy = None
        # Consider enemy data fresh if scanned within last 30 ticks
        if self._enemy_x is not None and (self._tick - self._enemy_scan_tick) <= 30:
            enemy = {
                "x": round(self._enemy_x, 1),
                "y": round(self._enemy_y, 1),
                "energy": (
                    round(self._enemy_energy, 1)
                    if self._enemy_energy is not None
                    else None
                ),
                "distance": (
                    round(self._enemy_distance, 1)
                    if self._enemy_distance is not None
                    else None
                ),
            }
        return {
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "heading": round(self.direction, 1),
            "gun_heading": round(self.gun_direction, 1),
            "radar_heading": round(self.radar_direction, 1),
            "energy": round(self.energy, 1),
            "enemy": enemy,
        }

    def _apply_strategy(self, s: dict):
        """Translate AI strategy dict into bot set_* calls for this tick."""
        forward = float(s.get("forward", 0))
        turn = float(s.get("turn", 0))
        gun_turn = float(s.get("gun_turn", 0))
        fire_power = float(s.get("fire", 0))
        radar_turn = float(s.get("radar_turn", 0))

        if forward >= 0:
            self.set_forward(forward)
        else:
            self.set_back(-forward)

        if turn >= 0:
            self.set_turn_right(turn)
        else:
            self.set_turn_left(-turn)

        if gun_turn >= 0:
            self.set_turn_gun_right(gun_turn)
        else:
            self.set_turn_gun_left(-gun_turn)

        if radar_turn >= 0:
            self.set_turn_radar_right(radar_turn)
        else:
            self.set_turn_radar_left(-radar_turn)

        if fire_power > 0:
            self.set_fire(min(fire_power, 3.0))

    def _async_query(self, state: dict):
        """Run in a background thread: query AI and update strategy if successful."""
        self._ai_running = True
        result = query_openrouter(state)
        if result is not None:
            with self._strategy_lock:
                self._strategy = result
            print(f"[AI] tick={self._tick} new strategy: {result}")
        self._ai_running = False

    # ── Main game loop ────────────────────────────────────────────────────────

    def run(self):
        # Allow gun and radar to rotate independently of body
        self.set_adjust_gun_for_body_turn(True)
        self.set_adjust_radar_for_body_turn(True)
        self.set_adjust_radar_for_gun_turn(True)

        while True:
            self._tick += 1

            # Every AI_QUERY_INTERVAL ticks launch an async AI request
            # (only if previous request is not still in flight)
            if self._tick % AI_QUERY_INTERVAL == 1 and not self._ai_running:
                state = self._current_state()
                t = threading.Thread(
                    target=self._async_query,
                    args=(state,),
                    daemon=True,
                )
                t.start()

            # Apply current strategy (default or latest from AI)
            with self._strategy_lock:
                s = dict(self._strategy)
            self._apply_strategy(s)

            self.go()

    # ── Event handlers ────────────────────────────────────────────────────────

    def on_scanned_bot(self, event: ScannedBotEvent):
        self._enemy_x = event.x
        self._enemy_y = event.y
        self._enemy_energy = event.energy
        dx = event.x - self.x
        dy = event.y - self.y
        self._enemy_distance = math.hypot(dx, dy)
        self._enemy_scan_tick = self._tick

    def on_hit_by_bullet(self, event: HitByBulletEvent):
        # Emergency dodge: flip turn direction to break out of bullet path
        with self._strategy_lock:
            current_turn = float(self._strategy.get("turn", 0))
            self._strategy["turn"] = -current_turn if current_turn != 0 else 90
            self._strategy["forward"] = -50

    def on_hit_wall(self, event: HitWallEvent):
        # Bounce away from wall immediately
        with self._strategy_lock:
            self._strategy["forward"] = -100
            self._strategy["turn"] = 90


if __name__ == "__main__":
    info = BotInfo(
        name=BOT_NAME,
        version="1.0",
        authors=["AidaCamp AI"],
    )
    bot = AIBot(bot_info=info, server_url="ws://localhost:7654")
    bot.start()
