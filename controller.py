#!/usr/bin/env python3
"""
Robocode Tank Royale — Auto-Controller
Подключается к серверу как контроллер, автоматически стартует бой при >= 2 ботах.
"""
import asyncio
import json
import logging
import sys

import websockets

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("controller")

SERVER_URL = "ws://localhost:7654"
MIN_BOTS   = 2
DELAY_BEFORE_START = 1
DELAY_AFTER_BATTLE = 3

# Полный gameSetup со всеми обязательными isXxxLocked полями
GAME_SETUP = {
    "gameType":                           "classic",
    "arenaWidth":                          800,
    "isArenaWidthLocked":                  False,
    "arenaHeight":                         600,
    "isArenaHeightLocked":                 False,
    "minNumberOfParticipants":             2,
    "isMinNumberOfParticipantsLocked":     False,
    "maxNumberOfParticipants":             None,
    "isMaxNumberOfParticipantsLocked":     False,
    "numberOfRounds":                      10,
    "isNumberOfRoundsLocked":              False,
    "gunCoolingRate":                      0.1,
    "isGunCoolingRateLocked":              False,
    "maxInactivityTurns":                  450,
    "isMaxInactivityTurnsLocked":          False,
    "turnTimeout":                         30000,
    "isTurnTimeoutLocked":                 False,
    "readyTimeout":                        1000000,
    "isReadyTimeoutLocked":                False,
    "defaultTurnsPerSecond":               10,
}


async def run():
    while True:
        try:
            log.info(f"Connecting {SERVER_URL} …")
            async with websockets.connect(SERVER_URL) as ws:
                session_id    = None
                bots          = []
                battle_active = False
                start_sent    = False

                async for raw in ws:
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        continue

                    mtype = msg.get("type", "?")
                    if mtype not in ("TickEventForObserver",):
                        log.info(f"← {mtype}  {json.dumps(msg)[:400]}")

                    # ── Шаг 1: приветствие сервера ──────────────────────────
                    if mtype == "ServerHandshake":
                        session_id = msg["sessionId"]
                        await ws.send(json.dumps({
                            "type":      "ControllerHandshake",
                            "sessionId": session_id,
                            "name":      "AutoController",
                            "version":   "1.0",
                            "author":    "AidaCamp",
                            "secret":    "",
                        }))
                        log.info("→ ControllerHandshake sent")

                    # ── Шаг 2: список ботов ──────────────────────────────────
                    elif mtype == "BotListUpdate":
                        bots = msg.get("bots", [])
                        log.info(f"  Bots online: {[b.get('name') for b in bots]}")

                        if len(bots) >= MIN_BOTS and not battle_active and not start_sent:
                            log.info(f"  {len(bots)} bots ready! Starting in {DELAY_BEFORE_START}s …")
                            await asyncio.sleep(DELAY_BEFORE_START)

                            addrs = [{"host": b["host"], "port": b["port"]} for b in bots]
                            start_msg = {
                                "type":         "StartGame",
                                "gameSetup":    GAME_SETUP,
                                "botAddresses": addrs,
                            }
                            log.info(f"→ StartGame  botAddresses={addrs}")
                            await ws.send(json.dumps(start_msg))
                            start_sent = True

                    # ── Бой начался ──────────────────────────────────────────
                    elif mtype in ("GameStartedEventForObserver",
                                   "GameStartedEventForController",
                                   "RoundStartedEvent"):
                        if not battle_active:
                            log.info("🚀 GAME STARTED!")
                        battle_active = True
                        start_sent    = True

                    # ── Бой закончился ───────────────────────────────────────
                    elif mtype in ("GameEndedEventForObserver",
                                   "GameEndedEventForController"):
                        log.info("🏁 GAME ENDED!")
                        battle_active = False
                        start_sent    = False
                        log.info(f"  Пауза {DELAY_AFTER_BATTLE}с перед следующим боем…")
                        await asyncio.sleep(DELAY_AFTER_BATTLE)

                    elif mtype == "GameAbortedEvent":
                        log.info("⚠️  GAME ABORTED!")
                        battle_active = False
                        start_sent    = False

                    elif mtype == "Error":
                        log.error(f"Server error: {msg}")
                        start_sent = False

        except websockets.exceptions.ConnectionClosed as e:
            log.warning(f"Connection closed: {e}")
        except Exception as e:
            log.error(f"Exception: {e}", exc_info=True)

        log.info("Reconnecting in 3s …")
        await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(run())
