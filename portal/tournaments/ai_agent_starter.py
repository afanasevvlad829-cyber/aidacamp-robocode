"""
AI Agent Arena — каждая команда делает агента-LLM, агенты ИГРАЮТ ПРОТИВ.
АРЕНА: текстовая среда. Раунд начинается, всем агентам приходит описание сцены.
Каждый отвечает 1 действием (на естественном языке). Судья-LLM оценивает.

ВАРИАНТЫ ИГР:
  1) "Дебаты по теме" — кто убедительнее аргументирует
  2) "Загадка-расследование" — кто первый вычислит злоумышленника
  3) "Переговоры" — поделить виртуальные ресурсы между 5 командами

Что делает команда:
  1. (без AI) Прописывает character_prompt — характер своего агента (вожак, дипломат, провокатор)
  2. (без AI) Прописывает strategy_prompt — какую цель преследует
  3. (без AI) Подключает 1 tool: например, поиск в Knowledge с фактами
  4. (потом) Тестирует против чужих агентов

Где AI помогает:
  + улучшить character_prompt (более яркий характер)
  + объяснить tool-calling

Где AI НЕ помогает:
  - НЕ писать ВСЮ стратегию — это и есть домашка
"""
import os, requests
from fastapi import FastAPI

app = FastAPI()

CHARACTER_PROMPT = """Ты — Зура, осторожный дипломат племени Орлов.
Цель: получить как можно больше ресурсов мирным путём.
Стиль: вежлив, аргументирован, не агрессивен.
Если кто-то угрожает — отвечаешь предложением союза против него.
Длина ответа: 1–3 предложения.
"""

@app.post("/turn")
def turn(state: dict):
    """state: {scene: '...', history: [...], my_resources: ..., other_teams: [...]}"""
    history_text = "\n".join([f"{m['team']}: {m['text']}" for m in state.get("history", [])[-10:]])

    user_message = f"""Сцена: {state['scene']}
История переговоров (последние 10 реплик):
{history_text}

Твои ресурсы: {state.get('my_resources', 0)}
Что ты говоришь команде? Один-два абзаца, в роли Зуры."""

    response = requests.post(
        "https://ai.aidacamp.ru/api/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['AISTUDIO_KEY']}"},
        json={
            "model": "smart",
            "messages": [
                {"role": "system", "content": CHARACTER_PROMPT},
                {"role": "user", "content": user_message},
            ],
            "stream": False,
            "temperature": 0.7,
        },
    )
    text = response.json()["choices"][0]["message"]["content"]
    return {"team": "Орлы", "text": text}

@app.get("/")
def info():
    return {"agent": "Зура из племени Орлов", "team_name": "Команда_Альфа"}
