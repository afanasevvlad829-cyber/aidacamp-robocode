#!/usr/bin/env python3
"""
AidaCamp Sparring Bot — v6
Исправлено: используем gun_bearing_to/radar_bearing_to (правильная система координат).
  positive bearing → поворот LEFT (CCW, увеличение math-угла)
  negative bearing → поворот RIGHT (CW, уменьшение math-угла)
Level 0: Турель — радарная блокировка с 15° перелётом
"""
import math
import os
import random

from robocode_tank_royale.bot_api import Bot, BotInfo
from robocode_tank_royale.bot_api.events import ScannedBotEvent, HitByBulletEvent

LEVEL = int(os.environ.get("TRAINING_LEVEL", "3"))


class SparringBot(Bot):
    _tick = 0
    _enemy_x = 400.0
    _enemy_y = 300.0
    _enemy_found = False
    _enemy_stale = 0

    def run(self):
        while True:
            self._tick += 1

            if LEVEL == 0:
                # ── Уровень 0: Турель ──────────────────────────────────────

                if self._enemy_found:
                    self._enemy_stale += 1
                    if self._enemy_stale > 60:
                        self._enemy_found = False
                        self._enemy_stale = 0

                if self._enemy_found:
                    ex, ey = self._enemy_x, self._enemy_y

                    # ── Радар: блокировка с +15° перелётом ─────────────────
                    # gun_bearing_to / radar_bearing_to возвращают значение в [-180,180]
                    # positive → повернуть LEFT (CCW), negative → RIGHT (CW)
                    err_r = self.radar_bearing_to(ex, ey)
                    OVERSHOOT = 15
                    if err_r >= 0:
                        self.set_turn_radar_left(min(err_r + OVERSHOOT, 45))
                    else:
                        self.set_turn_radar_right(min(-err_r + OVERSHOOT, 45))

                    # ── Пушка: наводим на цель ─────────────────────────────
                    err_g = self.gun_bearing_to(ex, ey)
                    if err_g >= 0:
                        self.set_turn_gun_left(min(err_g, 20))
                    else:
                        self.set_turn_gun_right(min(-err_g, 20))

                    if abs(err_g) < 15:
                        self.set_fire(1.5)

                else:
                    # Поиск: крутим радар и пушку в одном направлении
                    self.set_turn_radar_right(20)
                    self.set_turn_gun_right(5)

                self.go()

            elif LEVEL == 1:
                self.go()

            elif LEVEL == 2:
                self.forward(150)
                self.turn_right(90)

            elif LEVEL == 3:
                self.set_forward(9999)
                self.set_turn_right(4)
                self.go()

            elif LEVEL == 4:
                self.set_forward(9999)
                self.set_turn_right(4)
                if self._tick % 30 == 0 and self._enemy_found:
                    err_g = self.gun_bearing_to(self._enemy_x, self._enemy_y)
                    if err_g >= 0:
                        self.set_turn_gun_left(err_g)
                    else:
                        self.set_turn_gun_right(-err_g)
                    self.set_fire(1.0)
                self.go()

            else:
                # ── Уровень 5: активный боец ──────────────────────────────
                self.set_forward(9999)
                self.set_turn_right(5)
                if self._enemy_found:
                    err_g = self.gun_bearing_to(self._enemy_x, self._enemy_y)
                    if err_g >= 0:
                        self.set_turn_gun_left(min(err_g, 20))
                    else:
                        self.set_turn_gun_right(min(-err_g, 20))
                    self.set_fire(1.5)
                self.set_turn_radar_right(45)
                self.go()

    def on_scanned_bot(self, event: ScannedBotEvent):
        self._enemy_found = True
        self._enemy_x = event.x
        self._enemy_y = event.y
        if LEVEL == 0:
            self._enemy_stale = 0
            # Стреляем сразу при скане если пушка уже примерно направлена
            err_g = self.gun_bearing_to(event.x, event.y)
            if abs(err_g) < 20:
                self.set_fire(1.5)

    def on_hit_by_bullet(self, event: HitByBulletEvent):
        if LEVEL >= 4:
            self.set_turn_right(random.choice([90, -90]))


if __name__ == "__main__":
    info = BotInfo(
        name=f"SparringBot-L{LEVEL}",
        version="1.0",
        authors=["AidaCamp"],
    )
    bot = SparringBot(bot_info=info, server_url="ws://localhost:7654")
    bot.start()
