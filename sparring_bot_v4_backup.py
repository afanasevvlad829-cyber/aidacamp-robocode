#!/usr/bin/env python3
"""
AidaCamp Sparring Bot — v4
Level 0: Турель — радарная блокировка, точное прицеливание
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
                # ── Уровень 0: Турель с радарной блокировкой ──────────────

                if self._enemy_found:
                    self._enemy_stale += 1
                    if self._enemy_stale > 30:
                        self._enemy_found = False
                        self._enemy_stale = 0

                if self._enemy_found:
                    dx = self._enemy_x - self.x
                    dy = self._enemy_y - self.y
                    aim = math.degrees(math.atan2(dx, dy)) % 360

                    # ── Радар: блокируемся на цели, скан каждый тик ───────
                    err_r = aim - self.radar_direction
                    while err_r > 180:  err_r -= 360
                    while err_r < -180: err_r += 360
                    # Доворачиваем к цели на полной скорости (45°/тик)
                    if err_r >= 0:
                        self.set_turn_radar_right(min(err_r, 45))
                    else:
                        self.set_turn_radar_left(min(-err_r, 45))

                    # ── Пушка: наводимся на цель ──────────────────────────
                    err_g = aim - self.gun_direction
                    while err_g > 180:  err_g -= 360
                    while err_g < -180: err_g += 360
                    if err_g >= 0:
                        self.set_turn_gun_right(min(err_g, 20))
                    else:
                        self.set_turn_gun_left(min(-err_g, 20))

                    # Стреляем когда пушка направлена достаточно точно
                    if abs(err_g) < 15:
                        self.set_fire(1.5)

                else:
                    # Режим поиска: крутим и радар и пушку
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
                    dx = self._enemy_x - self.x
                    dy = self._enemy_y - self.y
                    angle = math.degrees(math.atan2(dx, dy)) % 360
                    turn = angle - self.gun_direction
                    while turn > 180:  turn -= 360
                    while turn < -180: turn += 360
                    if turn >= 0:
                        self.set_turn_gun_right(turn)
                    else:
                        self.set_turn_gun_left(-turn)
                    self.set_fire(1.0)
                self.go()

            else:
                # ── Уровень 5: активный боец ──────────────────────────────
                self.set_forward(9999)
                self.set_turn_right(5)
                if self._enemy_found:
                    dx = self._enemy_x - self.x
                    dy = self._enemy_y - self.y
                    angle = math.degrees(math.atan2(dx, dy)) % 360
                    turn = angle - self.gun_direction
                    while turn > 180:  turn -= 360
                    while turn < -180: turn += 360
                    if turn >= 0:
                        self.set_turn_gun_right(min(turn, 20))
                    else:
                        self.set_turn_gun_left(min(-turn, 20))
                    self.set_fire(1.5)
                self.set_turn_radar_right(45)
                self.go()

    def on_scanned_bot(self, event: ScannedBotEvent):
        self._enemy_found = True
        self._enemy_x = event.x
        self._enemy_y = event.y
        if LEVEL == 0:
            self._enemy_stale = 0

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
