#!/usr/bin/env python3
"""
Robocode Tank Royale — Bot Runner API  v2
Endpoints:
  POST /api/bot/run              — запустить бота студента
  POST /api/bot/stop             — остановить бота студента
  GET  /api/bot/status           — статус + лог

  POST /api/bot/train            — запустить тренировку (уровень + код)
  POST /api/bot/sparring/level   — сменить уровень спаррингового бота
  POST /api/bot/sparring/stop    — остановить спаррингового бота
"""
import os
import re
import signal
import subprocess
import tempfile
import threading
import time

from flask import Flask, request, jsonify

app = Flask(__name__)

# ── Текущие процессы ─────────────────────────────────────────────────────────
student_bot  = None
student_pid  = None
sparring_bot = None
sparring_pid = None
current_level = 3
bot_log      = []
bot_lock     = threading.Lock()

SPARRING_SCRIPT = "/opt/robocode/sparring_bot.py"

FORBIDDEN = [
    "import os", "import subprocess", "import sys",
    "open(", "__import__", "exec(", "eval(", "shutil",
]

# ── Шаблон обёртки для кода студента ────────────────────────────────────────
BOT_WRAPPER = """\
from robocode_tank_royale.bot_api import Bot, BotInfo
from robocode_tank_royale.bot_api.events import (
    ScannedBotEvent, HitByBulletEvent, HitWallEvent, HitBotEvent,
    BulletHitBotEvent,
)
import math
import random

class StudentBot(Bot):
{body}

if __name__ == "__main__":
    info = BotInfo(name={name!r}, version="1.0", authors=["Student"])
    bot = StudentBot(bot_info=info, server_url="ws://localhost:7654")
    bot.start()
"""


def indent(code: str) -> str:
    return "\n".join("    " + l for l in code.split("\n"))


def _kill(proc):
    if proc and proc.poll() is None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            time.sleep(0.4)
            if proc.poll() is None:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass



def _kill_orphan_bots():
    """Kill ALL orphaned bot processes — ai_bot, sparring_bot, student bots.
    Any of these left connected to the server cause premature game starts."""
    subprocess.run(["pkill", "-9", "-f", "ai_bot.py"],     capture_output=True)
    subprocess.run(["pkill", "-9", "-f", "sparring_bot.py"], capture_output=True)
    subprocess.run(["pkill", "-9", "-f", "student_bot_"],   capture_output=True)
    time.sleep(2.0)  # let Robocode server detect WebSocket disconnections


def _read_output(proc):
    global bot_log
    bot_log = []
    for line in iter(proc.stdout.readline, b""):
        decoded = line.decode("utf-8", errors="replace").rstrip()
        bot_log.append(decoded)
        if len(bot_log) > 300:
            bot_log = bot_log[-300:]


def _start_sparring(level: int):
    global sparring_bot, sparring_pid
    _kill(sparring_bot)
    time.sleep(0.5)
    env = os.environ.copy()
    env["TRAINING_LEVEL"] = str(level)
    proc = subprocess.Popen(
        ["python3", SPARRING_SCRIPT],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        preexec_fn=os.setsid,
        env=env,
    )
    sparring_bot = proc
    sparring_pid = proc.pid
    return proc


def _start_student(code: str, name: str):
    global student_bot, student_pid, bot_log
    bot_log = []

    for bad in FORBIDDEN:
        if bad in code:
            raise ValueError(f"Запрещено: {bad}")

    full_code = BOT_WRAPPER.format(body=indent(code), name=name)
    tmp = tempfile.NamedTemporaryFile(
        suffix=".py", delete=False, dir="/tmp", prefix="student_bot_"
    )
    tmp.write(full_code.encode())
    tmp.close()

    _kill(student_bot)
    time.sleep(0.3)

    proc = subprocess.Popen(
        ["python3", tmp.name],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        preexec_fn=os.setsid,
    )
    student_bot = proc
    student_pid = proc.pid
    t = threading.Thread(target=_read_output, args=(proc,), daemon=True)
    t.start()
    return proc


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"]  = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
    return resp


# ── /api/bot/run ─────────────────────────────────────────────────────────────
@app.route("/api/bot/run", methods=["POST", "OPTIONS"])
def run_bot():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    data = request.get_json(force=True)
    code = data.get("code", "").strip("\n")
    name = (data.get("name", "MyBot") or "MyBot").strip()[:20]
    with bot_lock:
        try:
            proc = _start_student(code, name)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    return jsonify({"status": "started", "pid": proc.pid})


# ── /api/bot/train ───────────────────────────────────────────────────────────
@app.route("/api/bot/train", methods=["POST", "OPTIONS"])
def train():
    """Запустить тренировку: сначала sparring на нужном уровне, потом бот студента."""
    if request.method == "OPTIONS":
        return jsonify({}), 200
    global current_level
    data  = request.get_json(force=True)
    level = int(data.get("level", 3))
    code  = data.get("code", "").strip("\n")
    name  = (data.get("name", "Student") or "Student").strip()[:20]

    current_level = level
    with bot_lock:
        # 0. Чистое состояние: убиваем всё, включая orphaned ai_bot.py
        _kill(student_bot)
        _kill(sparring_bot)
        for _proc in list(ai_bots.values()):
            _kill(_proc)
        ai_bots.clear()
        _kill_orphan_bots()  # wait 2s for server to drop stale connections
        # 1. Запускаем спаррингового бота нужного уровня
        _start_sparring(level)
        time.sleep(1.0)   # дать время подключиться к серверу
        # 2. Запускаем бота студента
        try:
            proc = _start_student(code, name)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    return jsonify({"status": "started", "level": level, "pid": proc.pid})


# ── /api/bot/sparring/level ──────────────────────────────────────────────────
@app.route("/api/bot/sparring/level", methods=["POST", "OPTIONS"])
def sparring_level():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    global current_level
    data  = request.get_json(force=True)
    level = int(data.get("level", 3))
    current_level = level
    with bot_lock:
        _start_sparring(level)
    return jsonify({"status": "started", "level": level, "pid": sparring_pid})


# ── /api/bot/sparring/stop ───────────────────────────────────────────────────
@app.route("/api/bot/sparring/stop", methods=["POST", "OPTIONS"])
def sparring_stop():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    with bot_lock:
        _kill(sparring_bot)
    return jsonify({"status": "stopped"})


# ── /api/bot/stop ────────────────────────────────────────────────────────────
@app.route("/api/bot/stop", methods=["POST", "OPTIONS"])
def stop_bot():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    with bot_lock:
        _kill(student_bot)
        _kill(sparring_bot)
    return jsonify({"status": "stopped"})


# ── /api/bot/status ──────────────────────────────────────────────────────────
@app.route("/api/bot/status", methods=["GET"])
def status():
    with bot_lock:
        s_st = "idle"
        if student_bot:
            s_st = "running" if student_bot.poll() is None else "exited"
        sp_st = "idle"
        if sparring_bot:
            sp_st = "running" if sparring_bot.poll() is None else "exited"
        return jsonify({
            "student":  s_st,
            "sparring": sp_st,
            "level":    current_level,
            "pid":      student_pid,
            "log":      bot_log[-30:],
        })




# ── AI-боты (для битвы моделей) ───────────────────────────────────────────
ai_bots    = {}   # {slot_name: process}
ai_pids    = {}

AVAILABLE_MODELS = {
    "gpt-5.4-mini":    "openai/gpt-5.4-mini",
    "claude-haiku":    "anthropic/claude-haiku-latest",
    "gemini-flash":    "google/gemini-flash-latest",
    "deepseek-flash":  "deepseek/deepseek-v4-flash:free",
    "qwen-flash":      "qwen/qwen3.6-flash",
    "mistral-small":   "mistralai/mistral-small-2603",
}

AI_BOT_SCRIPT = "/opt/robocode/ai_bot.py"


def _start_ai_bot(slot: str, model_key: str):
    """Запустить AI-бота для указанного слота (model_key — ключ из AVAILABLE_MODELS)."""
    global ai_bots, ai_pids
    if slot in ai_bots:
        _kill(ai_bots[slot])

    model_id = AVAILABLE_MODELS.get(model_key, model_key)
    display_name = model_key[:20]
    env = os.environ.copy()
    env["MODEL"]    = model_id
    env["BOT_NAME"] = display_name

    proc = subprocess.Popen(
        ["python3", AI_BOT_SCRIPT],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        preexec_fn=os.setsid,
        env=env,
    )
    ai_bots[slot] = proc
    ai_pids[slot] = proc.pid
    return proc


@app.route("/api/bot/ai-battle", methods=["POST", "OPTIONS"])
def ai_battle():
    """Запустить битву двух (или более) AI-моделей.
    Body: {"models": ["gpt-5.4-mini", "claude-haiku"]}
    """
    if request.method == "OPTIONS":
        return jsonify({}), 200

    data   = request.get_json(force=True)
    models = data.get("models", [])
    if len(models) < 2:
        return jsonify({"error": "Нужно минимум 2 модели"}), 400

    with bot_lock:
        # Останавливаем всё что было
        _kill(student_bot)
        _kill(sparring_bot)
        for proc in ai_bots.values():
            _kill(proc)
        ai_bots.clear()
        ai_pids.clear()
        time.sleep(0.5)

        started = {}
        for i, model_key in enumerate(models[:4]):   # не больше 4 участников
            slot = f"bot{i+1}"
            proc = _start_ai_bot(slot, model_key)
            started[slot] = {"model": model_key, "pid": proc.pid}
            time.sleep(0.3)   # небольшая пауза между запусками

    return jsonify({"status": "started", "bots": started})


@app.route("/api/bot/ai-battle/stop", methods=["POST", "OPTIONS"])
def ai_battle_stop():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    with bot_lock:
        for proc in ai_bots.values():
            _kill(proc)
        ai_bots.clear()
        ai_pids.clear()
    return jsonify({"status": "stopped"})


@app.route("/api/bot/models", methods=["GET"])
def list_models():
    return jsonify({"models": AVAILABLE_MODELS})



# ── /api/bot/tps ─────────────────────────────────────────────────────────────
@app.route('/api/bot/tps', methods=['POST', 'OPTIONS'])
def set_tps():
    """Изменить скорость симуляции (ходов в секунду)."""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    import websocket as ws_client, json as _json
    data = request.get_json(force=True)
    tps  = max(1, min(int(data.get('tps', 10)), 50))
    try:
        ws = ws_client.create_connection('ws://localhost:7654', timeout=3)
        raw = ws.recv()
        msg = _json.loads(raw)
        session_id = msg.get('sessionId', '')
        ws.send(_json.dumps({
            'type': 'ControllerHandshake',
            'sessionId': session_id,
            'name': 'TpsController',
            'version': '1.0',
            'author': 'AidaCamp',
            'secret': '',
        }))
        ws.recv()  # ControllerHandshake ack
        ws.send(_json.dumps({'type': 'ChangeTps', 'tps': tps}))
        ws.close()
        return jsonify({'status': 'ok', 'tps': tps})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8095, debug=False)
