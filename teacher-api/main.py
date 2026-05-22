"""
Teacher Dashboard API — агрегирует данные для кабинета преподавателя
- Postgres aistudio_webui — пользователи, чаты, сообщения
- Postgres aistudio_litellm — расходы
"""
import os, json, time
from datetime import datetime, timedelta
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
import psycopg2
import psycopg2.extras

app = FastAPI(title="Teacher Dashboard API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], allow_credentials=True)

import urllib.request
import urllib.error

WEBUI_INTERNAL_URL = os.environ.get("WEBUI_INTERNAL_URL", "http://open-webui:8080")

def auth(authorization: str = Header(None), cookie: str = Header(None)):
    """Проверяем сессию Open WebUI: пересылаем токен в /api/v1/auths/"""
    headers = {}
    if authorization:
        headers["Authorization"] = authorization
    if cookie:
        headers["Cookie"] = cookie
    if not headers:
        raise HTTPException(401, "No auth")

    try:
        req = urllib.request.Request(f"{WEBUI_INTERNAL_URL}/api/v1/auths/", headers=headers)
        with urllib.request.urlopen(req, timeout=5) as r:
            user = json.loads(r.read())
            if user.get("role") not in ("admin",):
                raise HTTPException(403, "Only admin/teacher allowed")
            return user
    except urllib.error.HTTPError as e:
        raise HTTPException(401, f"Auth failed: {e.code}")
    except Exception as e:
        raise HTTPException(503, f"Auth check unavailable: {e}")


WEBUI_DB = dict(
    host=os.environ.get("PG_HOST", "host.docker.internal"),
    user="aistudio",
    password=os.environ["PG_PASSWORD"],
    dbname="aistudio_webui",
)
LITELLM_DB = {**WEBUI_DB, "dbname": "aistudio_litellm"}




def webui_query(sql, params=None):
    conn = psycopg2.connect(**WEBUI_DB)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(sql, params or ())
    rows = cur.fetchall()
    cur.close(); conn.close()
    return [dict(r) for r in rows]

def litellm_query(sql, params=None):
    try:
        conn = psycopg2.connect(**LITELLM_DB)
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql, params or ())
        rows = cur.fetchall()
        cur.close(); conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        return []

@app.get("/health")
def health():
    return {"ok": True, "ts": int(time.time())}

@app.get("/api/teacher/students")
def students(_=Depends(auth)):
    """Список всех учеников с last_active, активностью, расходом сегодня"""
    now = int(time.time())
    today_start = now - (now % 86400)

    users = webui_query("""
        SELECT id, name, email, role, last_active_at, settings,
               COALESCE(profile_image_url, '') AS avatar
        FROM "user"
        WHERE role = 'user'
        ORDER BY COALESCE(last_active_at, 0) DESC
    """)

    # активность сегодня — сколько чатов у каждого
    msgs = webui_query("""
        SELECT user_id, COUNT(*) as cnt, MAX(created_at) as last_msg
        FROM chat_message
        WHERE created_at >= %s
        GROUP BY user_id
    """, (today_start,))
    msgs_by_user = {m["user_id"]: m for m in msgs}

    # расход — пробуем взять из LiteLLM. Если LiteLLM хранит spend по user_id из webui
    spend = litellm_query("""
        SELECT "user", SUM(spend) AS total
        FROM "LiteLLM_SpendLogs"
        WHERE "startTime" >= NOW() - INTERVAL '1 day'
        GROUP BY "user"
    """)
    spend_by_user = {s["user"]: float(s["total"] or 0) for s in spend}

    out = []
    for u in users:
        m = msgs_by_user.get(u["id"], {})
        last_active = u.get("last_active_at") or 0
        st = u.get("settings") or {}
        if isinstance(st, str):
            try: st = json.loads(st)
            except: st = {}
        paused_flag = bool(st.get("aida_paused", False))
        # статус: онлайн если last_active < 5 мин, активен < 15 мин, idle < 60 мин, иначе офлайн
        delta = now - last_active if last_active else 999999
        if delta < 300: status = "online"
        elif delta < 900: status = "active"
        elif delta < 3600: status = "idle"
        else: status = "offline"

        out.append({
            "id": u["id"],
            "name": u["name"] or u["email"],
            "email": u["email"],
            "avatar": u["avatar"],
            "status": status,
            "paused": paused_flag,
            "last_active": last_active,
            "messages_today": m.get("cnt", 0),
            "last_message_at": m.get("last_msg", 0),
            "spend_today": spend_by_user.get(u["email"], 0) or spend_by_user.get(u["id"], 0),
        })
    return out

@app.get("/api/teacher/student/{user_id}/chats")
def student_chats(user_id: str, _=Depends(auth)):
    """Список последних чатов ученика + последнее сообщение"""
    chats = webui_query("""
        SELECT c.id, c.title, c.updated_at,
               (SELECT content FROM chat_message m WHERE m.chat_id = c.id
                ORDER BY m.created_at DESC LIMIT 1) AS last_message
        FROM chat c
        WHERE c.user_id = %s
        ORDER BY c.updated_at DESC
        LIMIT 20
    """, (user_id,))
    return chats

@app.get("/api/teacher/student/{user_id}/messages")
def student_messages(user_id: str, _=Depends(auth)):
    """Последние 30 сообщений ученика"""
    msgs = webui_query("""
        SELECT id, chat_id, content, role, model, created_at
        FROM chat_message
        WHERE user_id = %s
        ORDER BY created_at DESC
        LIMIT 30
    """, (user_id,))
    return msgs

@app.get("/api/teacher/stats")
def stats(_=Depends(auth)):
    """Агрегаты класса"""
    now = int(time.time())
    today_start = now - (now % 86400)

    students_count = webui_query("SELECT COUNT(*) AS c FROM \"user\" WHERE role='user'")[0]["c"]
    online = webui_query("SELECT COUNT(*) AS c FROM \"user\" WHERE role='user' AND last_active_at > %s", (now - 300,))[0]["c"]
    msgs_today = webui_query("SELECT COUNT(*) AS c FROM chat_message WHERE created_at >= %s", (today_start,))[0]["c"]

    # Стоимость дня из LiteLLM
    spend_today = litellm_query("""
        SELECT COALESCE(SUM(spend), 0) AS total
        FROM "LiteLLM_SpendLogs"
        WHERE "startTime" >= NOW() - INTERVAL '1 day'
    """)
    cost = float((spend_today[0] or {}).get("total", 0)) if spend_today else 0

    return {
        "students_total": students_count,
        "online": online,
        "messages_today": msgs_today,
        "spend_today_usd": round(cost, 4),
        "spend_today_rub": round(cost * 95, 2),  # курс ~95
    }

@app.get("/api/teacher/alerts")
def alerts(_=Depends(auth)):
    """Простые алерты: перерасход, off-topic, длинный простой"""
    out = []
    # Перерасход — кто потратил >$0.50 за час
    big_spenders = litellm_query("""
        SELECT "user", SUM(spend) AS total
        FROM "LiteLLM_SpendLogs"
        WHERE "startTime" >= NOW() - INTERVAL '1 hour'
        GROUP BY "user"
        HAVING SUM(spend) > 0.50
    """)
    for s in big_spenders:
        out.append({
            "level": "danger",
            "type": "overspend",
            "user": s["user"],
            "text": f"Перерасход: ${float(s['total']):.2f} за час",
        })

    # Длинный простой — кто залогинен но 15+ мин без активности
    now = int(time.time())
    idle = webui_query("""
        SELECT name, email FROM "user"
        WHERE role='user' AND last_active_at BETWEEN %s AND %s
    """, (now - 3600, now - 900))
    for u in idle:
        out.append({
            "level": "warning",
            "type": "idle",
            "user": u["name"],
            "text": "Не активен 15+ минут — подойди",
        })

    return out


# ============= ВИДЖЕТ ЭНЕРГИИ ДЛЯ УЧЕНИКА =============
ENERGY_PER_REQUEST = 0.01  # 1 «энергия» = $0.01 потраченных
DEFAULT_LIMIT = 100        # 100 единиц энергии в день по умолчанию (≈$1)
FREE_MODELS = {'free-llama', 'free-gemini', 'free-gpt-oss', 'free-glm', 'spravochnik-aidacamp', 'ai_serial.ai-serial'}

@app.get("/api/student/energy")
def student_energy(user=Depends(auth)):
    """Возвращает остаток энергии текущего ученика на сегодня"""
    user_id = user.get("id")
    user_email = user.get("email")
    name = user.get("name")

    spend = litellm_query("""
        SELECT COALESCE(SUM(spend), 0) as total,
               COALESCE(SUM(CASE WHEN model NOT IN %s THEN 1 ELSE 0 END), 0) as paid_requests,
               COALESCE(SUM(CASE WHEN model IN %s THEN 1 ELSE 0 END), 0) as free_requests,
               COUNT(*) as total_requests,
               COALESCE(SUM(CASE WHEN cache_hit THEN 1 ELSE 0 END), 0) as cached
        FROM "LiteLLM_SpendLogs"
        WHERE "user" IN (%s, %s) AND "startTime" >= DATE_TRUNC('day', NOW())
    """, (tuple(FREE_MODELS), tuple(FREE_MODELS), user_email or '', user_id or ''))

    s = spend[0] if spend else {}
    total_spent = float(s.get("total", 0) or 0)
    paid_requests = int(s.get("paid_requests", 0) or 0)
    cached = int(s.get("cached", 0) or 0)
    total_requests = int(s.get("total_requests", 0) or 0)

    # Единиц использовано — на основе спенда платных моделей
    used = round(total_spent / ENERGY_PER_REQUEST)
    limit = DEFAULT_LIMIT
    remaining = max(0, limit - used)
    percent = round(used / limit * 100) if limit > 0 else 0

    return {
        "name": name,
        "limit": limit,
        "used": used,
        "remaining": remaining,
        "percent": percent,
        "cached_today": cached,
        "free_requests_today": int(s.get("free_requests", 0) or 0),
        "paid_requests_today": paid_requests,
    }


# ============= УПРАВЛЕНИЕ УЧЕНИКОМ =============
from fastapi import Body
from datetime import date

def _get_settings(user_id):
    rows = webui_query('SELECT settings FROM "user" WHERE id = %s', (user_id,))
    if not rows: return None, None
    s = rows[0]["settings"] or {}
    if isinstance(s, str):
        s = json.loads(s)
    return s, rows[0]

def _update_settings(user_id, settings):
    conn = psycopg2.connect(**WEBUI_DB)
    cur = conn.cursor()
    cur.execute('UPDATE "user" SET settings = %s::json, updated_at = %s WHERE id = %s',
                (json.dumps(settings), int(time.time()), user_id))
    conn.commit()
    cur.close(); conn.close()

@app.post("/api/teacher/student/{user_id}/bonus")
def give_bonus(user_id: str, body: dict = Body(default={}), me=Depends(auth)):
    amount = int(body.get("amount", 20))
    settings, row = _get_settings(user_id)
    if not row:
        raise HTTPException(404, "Ученик не найден")
    today = str(date.today())
    bonus = settings.setdefault("aida_bonus", {})
    bonus[today] = int(bonus.get(today, 0)) + amount
    _update_settings(user_id, settings)
    return {"ok": True, "bonus_today": bonus[today], "amount_added": amount}

@app.post("/api/teacher/student/{user_id}/pause")
def toggle_pause(user_id: str, body: dict = Body(default={}), me=Depends(auth)):
    paused = bool(body.get("paused", True))
    settings, row = _get_settings(user_id)
    if not row:
        raise HTTPException(404, "Ученик не найден")
    settings["aida_paused"] = paused
    settings["aida_paused_at"] = int(time.time()) if paused else 0
    _update_settings(user_id, settings)
    conn = psycopg2.connect(**WEBUI_DB)
    cur = conn.cursor()
    cur.execute('UPDATE auth SET active = %s WHERE id = %s', (not paused, user_id))
    conn.commit()
    cur.close(); conn.close()
    return {"ok": True, "paused": paused}

@app.get("/api/teacher/student/{user_id}/info")
def student_info(user_id: str, me=Depends(auth)):
    rows = webui_query('SELECT name, email FROM "user" WHERE id = %s', (user_id,))
    if not rows:
        raise HTTPException(404, "Ученик не найден")
    settings, _ = _get_settings(user_id)
    today = str(date.today())
    bonus_today = int((settings.get("aida_bonus", {}) or {}).get(today, 0)) if settings else 0
    paused = bool(settings.get("aida_paused", False)) if settings else False
    return {
        "id": user_id,
        "name": rows[0]["name"],
        "email": rows[0]["email"],
        "paused": paused,
        "bonus_today": bonus_today,
    }


# ============= БАЛАНСЫ ПРОВАЙДЕРОВ =============
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

def _http_get(url, headers, timeout=8):
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"_error": str(e)[:100]}

def _openrouter_balance():
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        return {"name": "OpenRouter", "status": "no_key", "amount": None}
    cr = _http_get("https://openrouter.ai/api/v1/credits", {"Authorization": f"Bearer {key}"})
    ak = _http_get("https://openrouter.ai/api/v1/auth/key", {"Authorization": f"Bearer {key}"})
    if "_error" in cr or "_error" in ak:
        return {"name": "OpenRouter", "status": "error", "error": cr.get("_error") or ak.get("_error")}
    d = cr.get("data", {})
    used = float(d.get("total_usage", 0))
    total = float(d.get("total_credits", 0))
    a = ak.get("data", {})
    return {
        "name": "OpenRouter",
        "status": "ok",
        "amount": round(total - used, 2),
        "currency": "USD",
        "topup_url": "https://openrouter.ai/settings/credits",
        "details": {
            "total_credits": total,
            "total_usage": round(used, 2),
            "usage_today": round(float(a.get("usage_daily", 0)), 4),
            "usage_week":  round(float(a.get("usage_weekly", 0)), 2),
            "usage_month": round(float(a.get("usage_monthly", 0)), 2),
        }
    }

def _openrouter_free_limit():
    """Лимиты для :free моделей через OpenRouter.
    Правило OpenRouter: при >= $10 кредитов всего — 1000 free req/день, иначе 50/день."""
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        return {"name": "Бесплатные модели OpenRouter", "status": "no_key"}
    ak = _http_get("https://openrouter.ai/api/v1/auth/key", {"Authorization": f"Bearer {key}"})
    cr = _http_get("https://openrouter.ai/api/v1/credits", {"Authorization": f"Bearer {key}"})
    if "_error" in ak:
        return {"name": "Бесплатные модели OpenRouter", "status": "error", "error": ak["_error"]}
    total_credits = float((cr.get("data") or {}).get("total_credits", 0)) if cr else 0
    daily_limit = 1000 if total_credits >= 10 else 50
    return {
        "name": "Бесплатные модели OpenRouter",
        "status": "limit",
        "amount": None,
        "limit_daily": daily_limit,
        "models": "free-llama, free-gemini, free-glm, free-gpt-oss",
        "note": f"{daily_limit} запросов в день · общий пул на весь класс",
        "topup_url": "https://openrouter.ai/docs/api-reference/limits",
    }

def _litellm_month_spend():
    """Сколько потрачено через LiteLLM за месяц — из его БД"""
    rows = litellm_query("""
        SELECT COALESCE(SUM(spend), 0) AS total
        FROM "LiteLLM_SpendLogs"
        WHERE "startTime" >= NOW() - INTERVAL '30 days'
    """)
    total = float(rows[0]["total"]) if rows else 0
    return {"name": "LiteLLM (за 30 дней)", "status": "ok", "amount": round(total, 2), "currency": "USD"}

def _yandex_balance():
    """YandexGPT через openai-compatible — биллинг в Yandex Cloud Console"""
    try:
        rows = litellm_query("""
            SELECT COALESCE(SUM(spend), 0) AS total
            FROM "LiteLLM_SpendLogs"
            WHERE "startTime" >= NOW() - INTERVAL '30 days'
              AND model LIKE '%yandex%'
        """)
        spent = float(rows[0]["total"]) if rows else 0
    except Exception:
        spent = 0
    return {"name": "YandexGPT", "status": "manual",
            "amount": None, "spent_month": round(spent, 4), "currency": "RUB",
            "note": "Биллинг — в Yandex Cloud Console",
            "topup_url": "https://console.cloud.yandex.ru/billing"}

def _gigachat_balance():
    """Баланс GigaChat — берём через LiteLLM (он внутри держит ключ)"""
    try:
        rows = litellm_query("""
            SELECT COALESCE(SUM(spend), 0) AS total
            FROM "LiteLLM_SpendLogs"
            WHERE "startTime" >= NOW() - INTERVAL '30 days'
              AND model LIKE '%gigachat%'
        """)
        spent = float(rows[0]["total"]) if rows else 0
    except Exception:
        spent = 0
    return {"name": "GigaChat (Сбер)", "status": "manual",
            "amount": None, "spent_month": round(spent, 4), "currency": "RUB",
            "note": "Баланс — в личном кабинете Сбера",
            "topup_url": "https://developers.sber.ru/studio"}

def _yandex_speechkit_spend():
    """Сколько потрачено через Yandex SpeechKit (TTS) — по логам контейнера"""
    return {"name": "Yandex SpeechKit", "status": "manual",
            "amount": None,
            "note": "TTS для голосовых туров — биллинг в Yandex Cloud",
            "topup_url": "https://console.cloud.yandex.ru/billing"}

@app.get("/api/teacher/balances")
def balances(me=Depends(auth)):
    """Балансы всех платных провайдеров моделей"""
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda f: f(), [
            _openrouter_balance, _openrouter_free_limit, _yandex_balance, _gigachat_balance, _yandex_speechkit_spend, _litellm_month_spend
        ]))
    return {"providers": results}


# ============= ПОЛНАЯ ИНФА УЧЕНИКА =============
def _msg_content(content):
    """content в БД может быть строкой или JSON — нормализуем"""
    if content is None: return ""
    if isinstance(content, str):
        try:
            v = json.loads(content)
            return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        except: return content
    if isinstance(content, dict):
        return json.dumps(content, ensure_ascii=False)
    return str(content)

@app.get("/api/teacher/student/{user_id}/full")
def student_full(user_id: str, me=Depends(auth)):
    """Все чаты ученика + последние сообщения каждого"""
    rows = webui_query('SELECT id, name, email, last_active_at, settings FROM "user" WHERE id = %s', (user_id,))
    if not rows:
        raise HTTPException(404, "Ученик не найден")
    u = rows[0]
    st = u.get("settings") or {}
    if isinstance(st, str):
        try: st = json.loads(st)
        except: st = {}
    today = str(date.today())
    bonus_today = int((st.get("aida_bonus", {}) or {}).get(today, 0))
    paused = bool(st.get("aida_paused", False))

    # Чаты с количеством сообщений и последним сообщением
    chats = webui_query("""
        SELECT c.id, c.title, c.updated_at,
               (SELECT COUNT(*) FROM chat_message m WHERE m.chat_id = c.id) AS msg_count,
               (SELECT content FROM chat_message m WHERE m.chat_id = c.id ORDER BY m.created_at DESC LIMIT 1) AS last_msg,
               (SELECT model_id FROM chat_message m WHERE m.chat_id = c.id AND m.role='assistant' ORDER BY m.created_at DESC LIMIT 1) AS last_model
        FROM chat c
        WHERE c.user_id = %s AND COALESCE(c.archived, false) = false
        ORDER BY c.updated_at DESC
        LIMIT 30
    """, (user_id,))
    chats_out = []
    for c in chats:
        chats_out.append({
            "id": c["id"], "title": c["title"], "updated_at": c["updated_at"],
            "msg_count": c["msg_count"],
            "last_msg": _msg_content(c["last_msg"])[:200],
            "last_model": c["last_model"],
        })

    # Расход за сегодня и неделю
    spend = litellm_query("""
        SELECT
          COALESCE(SUM(CASE WHEN "startTime" >= DATE_TRUNC('day', NOW()) THEN spend ELSE 0 END), 0) AS today,
          COALESCE(SUM(CASE WHEN "startTime" >= NOW() - INTERVAL '7 days' THEN spend ELSE 0 END), 0) AS week,
          COALESCE(SUM(CASE WHEN "startTime" >= DATE_TRUNC('day', NOW()) THEN 1 ELSE 0 END), 0) AS req_today,
          COUNT(*) AS req_total
        FROM "LiteLLM_SpendLogs" WHERE "user" IN (%s, %s)
    """, (u["email"] or '', user_id))
    s = spend[0] if spend else {}

    return {
        "id": u["id"], "name": u["name"], "email": u["email"],
        "last_active": u.get("last_active_at") or 0,
        "paused": paused, "bonus_today": bonus_today,
        "spend_today": float(s.get("today", 0)),
        "spend_week":  float(s.get("week", 0)),
        "req_today":   int(s.get("req_today", 0)),
        "req_total":   int(s.get("req_total", 0)),
        "chats": chats_out,
    }

@app.get("/api/teacher/student/{user_id}/chat/{chat_id}")
def student_chat(user_id: str, chat_id: str, me=Depends(auth)):
    """Все сообщения одного чата ученика — для просмотра в стиле Langfuse"""
    msgs = webui_query("""
        SELECT id, role, content, model_id, created_at, usage, done
        FROM chat_message
        WHERE chat_id = %s AND user_id = %s
        ORDER BY created_at ASC
    """, (chat_id, user_id))
    out = []
    for m in msgs:
        out.append({
            "id": m["id"], "role": m["role"],
            "content": _msg_content(m["content"]),
            "model": m["model_id"],
            "created_at": m["created_at"],
            "usage": m["usage"],
            "done": m["done"],
        })
    return {"messages": out, "total": len(out)}
