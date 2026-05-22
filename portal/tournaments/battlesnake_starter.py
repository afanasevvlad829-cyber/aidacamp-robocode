"""
Battlesnake — стартер на Python (FastAPI)
ИГРА: змейка должна выжить и собрать как можно больше еды.
ПРАВИЛА: AI-судья (Battlesnake.com) каждые 500 мс шлёт твоему боту состояние —
ты возвращаешь направление: up | down | left | right.

Запуск:
  pip install fastapi uvicorn
  uvicorn battlesnake_starter:app --host 0.0.0.0 --port 8000

Регистрация: https://play.battlesnake.com → Create Snake → URL = http://твой-сервер:8000

Что сделать команде сегодня (без AI):
  1. Реализовать get_safe_moves() — НЕ врезаться в стены и в свой хвост
  2. Реализовать find_food_direction() — повернуть к ближайшей еде через манхэттен
  3. (вечер) Реализовать поиск пути BFS — самое сложное

Где AI помогает:
  + объяснить, что такое манхэттенское расстояние
  + найти typo в твоём коде
  + объяснить BFS на пальцах

Где AI НЕ помогает:
  - НЕ просить «напиши move() за меня»
  - НЕ просить готовый BFS — только теорию
"""
from fastapi import FastAPI

app = FastAPI()

# === Метаинформация о змейке ===
@app.get("/")
def info():
    return {
        "apiversion": "1",
        "author": "название_команды",
        "color":   "#ec9b44",   # цвет команды
        "head":    "default",
        "tail":    "default",
    }

# === Старт игры ===
@app.post("/start")
def start(game_state: dict):
    return {}

# === Конец игры ===
@app.post("/end")
def end(game_state: dict):
    return {}

# === Главная функция: куда идти ===
@app.post("/move")
def move(game_state: dict):
    # ВЫ работаете тут!
    me   = game_state["you"]
    head = me["body"][0]
    board = game_state["board"]

    # Все возможные ходы
    moves = {
        "up":    {"x": head["x"],     "y": head["y"]+1},
        "down":  {"x": head["x"],     "y": head["y"]-1},
        "left":  {"x": head["x"]-1,   "y": head["y"]},
        "right": {"x": head["x"]+1,   "y": head["y"]},
    }

    # ЗАДАЧА 1: убрать ходы за стену
    safe = {}
    for direction, pos in moves.items():
        # TODO: проверить что pos.x в [0, board.width)
        # TODO: проверить что pos.y в [0, board.height)
        # TODO: проверить что pos не в твоём теле me["body"][:-1]
        safe[direction] = pos  # пока считаем все безопасными

    # ЗАДАЧА 2: повернуть к ближайшей еде
    if board["food"]:
        food = board["food"][0]
        # TODO: найти направление, которое уменьшает |head.x - food.x| + |head.y - food.y|
        pass

    # ЗАДАЧА 3 (со звёздочкой): BFS — найти путь до еды через свободные клетки
    pass

    # Пока — возвращаем первый безопасный
    chosen = list(safe.keys())[0] if safe else "up"
    return {"move": chosen}
