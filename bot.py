# AI Business Bot Architect - Private Edition
# SQLite * RAG * Итерации * История

import os, logging, zipfile, io, asyncio, httpx, base64, json, re, sqlite3
from datetime import datetime
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters, ConversationHandler
)
from groq import Groq
from aiohttp import web

load_dotenv()

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY       = os.getenv("GROQ_API_KEY")
TAVILY_API_KEY     = os.getenv("TAVILY_API_KEY")
WEBHOOK_URL        = os.getenv("WEBHOOK_URL", "https://your-app.onrender.com")
DB_PATH            = os.getenv("DB_PATH", "architect.db")

# ─── СОСТОЯНИЯ ──────────────────────────────────────────────────────────────
(
    CHOOSING_NICHE,
    CHOOSING_PLATFORM,
    ENTERING_BUSINESS_INFO,
    UPLOADING_PHOTO,
    ENTERING_FEATURES,
    ENTERING_TOKENS,
    ITERATING,
) = range(7)

# ─── НИШИ ───────────────────────────────────────────────────────────────────
NICHES = {
    "restaurant": {"emoji": "🍽️", "name": "Ресторан / Кафе / Бар",          "hint": "ресторан чатбот меню бронирование"},
    "banquet":    {"emoji": "🎊", "name": "Банкет / Той / Свадьба",           "hint": "банкетный зал той бронирование казахстан"},
    "beauty":     {"emoji": "💅", "name": "Салон красоты / Барбершоп",        "hint": "салон красоты запись чатбот"},
    "fitness":    {"emoji": "🏋️", "name": "Фитнес / Спорт / Йога",           "hint": "фитнес клуб чатбот запись"},
    "retail":     {"emoji": "🛍️", "name": "Магазин / Интернет-магазин",      "hint": "ecommerce chatbot catalog"},
    "medical":    {"emoji": "🏥", "name": "Медицина / Клиника",               "hint": "медицинская клиника запись врач"},
    "hotel":      {"emoji": "🏨", "name": "Отель / Хостел",                   "hint": "hotel booking chatbot"},
    "education":  {"emoji": "📚", "name": "Образование / Курсы",              "hint": "онлайн курсы образование чатбот"},
    "delivery":   {"emoji": "🚀", "name": "Доставка / Логистика",             "hint": "доставка логистика чатбот"},
    "realestate": {"emoji": "🏠", "name": "Недвижимость",                     "hint": "недвижимость риелтор чатбот"},
    "auto":       {"emoji": "🚗", "name": "Авто / Автосервис",                "hint": "автосервис чатбот запись"},
    "custom":     {"emoji": "✨", "name": "Другой бизнес",                    "hint": "business chatbot automation"},
}

PLATFORMS = {
    "telegram": {"name": "Telegram",           "emoji": "✈️", "tokens": ["BOT_TOKEN"],                              "labels": {"BOT_TOKEN": "Telegram Bot Token (@BotFather)"}},
    "whatsapp": {"name": "WhatsApp (Green-API)","emoji": "💬", "tokens": ["GREENAPI_ID", "GREENAPI_TOKEN"],          "labels": {"GREENAPI_ID": "Green-API Instance ID", "GREENAPI_TOKEN": "Green-API Token"}},
    "both":     {"name": "Telegram + WhatsApp","emoji": "🌐", "tokens": ["BOT_TOKEN", "GREENAPI_ID", "GREENAPI_TOKEN"],"labels": {"BOT_TOKEN": "Telegram Bot Token", "GREENAPI_ID": "Green-API Instance ID", "GREENAPI_TOKEN": "Green-API Token"}},
}

FEATURE_MAP = {
    "menu":      "интерактивное меню/каталог с категориями, описаниями и ценами",
    "booking":   "система записи/бронирования с выбором даты, времени, специалиста",
    "cart":      "корзина: добавление товаров, изменение количества, оформление заказа",
    "payment":   "Kaspi QR оплата / предоплата / задаток",
    "location":  "геолокация, адрес, 2GIS ссылка, часы работы",
    "reviews":   "сбор отзывов с оценкой 1-5 звёзд",
    "profile":   "личный кабинет: история заказов, бонусы",
    "analytics": "уведомления владельцу + ежедневный дайджест статистики",
    "newsletter":"рассылки и акции по всей базе пользователей",
    "ai_consult":"AI-консультант на Groq - отвечает на вопросы о бизнесе",
    "operator":  "переключение на живого оператора с уведомлением",
    "multilang": "мультиязычность: русский / казахский / английский",
    "sheets":    "сохранение заявок в Google Sheets",
    "reminder":  "напоминание клиенту за 24 часа до события/записи",
    "guests":    "расчёт стоимости по количеству гостей (банкеты/той)",
}

PLATFORM_HINTS = {
    "telegram": (
        "Используй python-telegram-bot v21 (async/await). "
        "InlineKeyboardMarkup для всех кнопок. ConversationHandler для диалогов. "
        "Храни данные в context.user_data. Полная обработка ошибок и логирование."
    ),
    "whatsapp": (
        "Используй Green-API REST API через httpx async. "
        "Polling через getNotification/deleteNotification. "
        "Кнопки через нумерованные варианты в тексте."
    ),
    "both": (
        "Единая архитектура: shared/logic.py - бизнес-логика, "
        "telegram_bot.py - python-telegram-bot v21, "
        "whatsapp_bot.py - Green-API polling, "
        "main.py - asyncio запуск обоих."
    ),
}

# ════════════════════════════════════════════════════════════════════════════
#  DATABASE
# ════════════════════════════════════════════════════════════════════════════

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS generations (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            niche         TEXT,
            platform      TEXT,
            business_info TEXT,
            features      TEXT,
            file_names    TEXT,
            created_at    TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.commit()
    conn.close()


def save_generation(niche, platform, business_info, features, files):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO generations (niche, platform, business_info, features, file_names) VALUES (?,?,?,?,?)",
        (niche, platform, business_info[:500], json.dumps(features), json.dumps(list(files.keys())))
    )
    conn.commit()
    conn.close()


def get_history(limit=5) -> list:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM generations ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_similar(niche, features, limit=3) -> list:
    """RAG - ищем похожие генерации по нише и функциям."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT business_info, features FROM generations WHERE niche=? ORDER BY created_at DESC LIMIT ?",
        (niche, limit * 3)
    ).fetchall()
    conn.close()
    results = []
    for r in rows:
        try:
            saved = json.loads(r["features"])
            overlap = len(set(features) & set(saved))
            if overlap > 0:
                results.append({"info": r["business_info"], "features": saved, "score": overlap})
        except Exception:
            pass
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]


# ════════════════════════════════════════════════════════════════════════════
#  KEYBOARDS
# ════════════════════════════════════════════════════════════════════════════

def niche_keyboard():
    rows = []
    items = list(NICHES.items())
    for i in range(0, len(items), 2):
        row = [
            InlineKeyboardButton(f"{v['emoji']} {v['name']}", callback_data=f"niche_{k}")
            for k, v in items[i:i+2]
        ]
        rows.append(row)
    return InlineKeyboardMarkup(rows)


def platform_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"{v['emoji']} {v['name']}", callback_data=f"platform_{k}")]
        for k, v in PLATFORMS.items()
    ])


def features_keyboard(selected: list):
    rows = []
    feats = list(FEATURE_MAP.items())
    for i in range(0, len(feats), 2):
        row = []
        for key, label in feats[i:i+2]:
            check = "✅" if key in selected else "◻️"
            short = label[:28] + "..." if len(label) > 30 else label
            row.append(InlineKeyboardButton(f"{check} {short}", callback_data=f"feat_{key}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(f"🚀 Генерировать ({len(selected)} функций)", callback_data="features_done")])
    return InlineKeyboardMarkup(rows)


def after_gen_keyboard(niche_key):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔧 Доработать", callback_data="iterate"),
         InlineKeyboardButton("📋 История", callback_data="my_history")],
        [InlineKeyboardButton("🔄 Новый бот", callback_data="restart")],
    ])


# ════════════════════════════════════════════════════════════════════════════
#  HANDLERS
# ════════════════════════════════════════════════════════════════════════════

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["selected_features"] = []

    total = get_history(limit=1000)
    text = (
        "🤖 *AI Business Bot Architect*\n\n"
        f"🗄 Ботов в базе: *{len(total)}*\n\n"
        "🔍 `/search` - поиск в интернете\n"
        "💬 `/ask` - вопрос с AI\n"
        "📊 `/analyze` - анализ бизнеса\n"
        "📋 `/history` - история генераций\n\n"
        "👇 *Выбери нишу:*"
    )
    send = update.message.reply_text if update.message else update.callback_query.edit_message_text
    await send(text, parse_mode="Markdown", reply_markup=niche_keyboard())
    return CHOOSING_NICHE


async def niche_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    niche_key = q.data.replace("niche_", "")
    context.user_data["niche"] = niche_key

    await q.edit_message_text(
        f"{NICHES[niche_key]['emoji']} *{NICHES[niche_key]['name']}*\n\n📱 *Выбери платформу:*",
        parse_mode="Markdown", reply_markup=platform_keyboard()
    )
    return CHOOSING_PLATFORM


async def platform_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    platform_key = q.data.replace("platform_", "")
    context.user_data["platform"] = platform_key
    context.user_data["tokens"] = {}
    context.user_data["token_index"] = 0

    await q.edit_message_text(
        f"✅ *{PLATFORMS[platform_key]['emoji']} {PLATFORMS[platform_key]['name']}*\n\n"
        "📝 *Расскажи о бизнесе:*\n\n"
        "* Название и описание\n"
        "* Услуги / товары\n"
        "* Город и режим работы\n"
        "* Особые пожелания\n\n"
        "_Чем подробнее - тем лучше код!_ 💡",
        parse_mode="Markdown"
    )
    return ENTERING_BUSINESS_INFO


async def business_info_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["business_info"] = update.message.text
    niche = NICHES.get(context.user_data.get("niche", "custom"), {})

    msg = await update.message.reply_text("🔍 Исследую нишу...")
    if TAVILY_API_KEY:
        result = await web_search(niche.get("hint", "business chatbot"))
        context.user_data["niche_research"] = result or ""
        await msg.edit_text("✅ Данные по нише собраны!")
    else:
        context.user_data["niche_research"] = ""
        await msg.delete()

    await update.message.reply_text(
        "📸 *Загрузи логотип или фото* (необязательно)",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⏭ Пропустить", callback_data="skip_photo")]])
    )
    return UPLOADING_PHOTO


async def photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    photo = update.message.photo[-1]
    file = await photo.get_file()
    photo_bytes = bytes(await file.download_as_bytearray())
    context.user_data["photo_desc"] = await analyze_photo(photo_bytes)
    selected = context.user_data.get("selected_features", [])
    await update.message.reply_text(
        "✅ Фото проанализировано!\n\n🎯 *Выбери функции:*",
        parse_mode="Markdown", reply_markup=features_keyboard(selected)
    )
    return ENTERING_FEATURES


async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    context.user_data["photo_desc"] = ""
    selected = context.user_data.get("selected_features", [])
    await q.edit_message_text(
        "🎯 *Выбери функции:*\n_(нажимай несколько, потом «Генерировать»)_",
        parse_mode="Markdown", reply_markup=features_keyboard(selected)
    )
    return ENTERING_FEATURES


async def feature_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    feat = q.data.replace("feat_", "")
    selected = context.user_data.get("selected_features", [])
    if feat in selected:
        selected.remove(feat)
        await q.answer("❌ Убрано")
    else:
        selected.append(feat)
        await q.answer("✅ Добавлено!")
    context.user_data["selected_features"] = selected
    await q.edit_message_text(
        f"🎯 *Выбери функции:* _(выбрано: {len(selected)})_",
        parse_mode="Markdown", reply_markup=features_keyboard(selected)
    )
    return ENTERING_FEATURES


async def features_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    platform_key = context.user_data["platform"]
    platform = PLATFORMS[platform_key]
    tokens_needed = platform["tokens"]

    if tokens_needed:
        context.user_data["token_index"] = 0
        first = tokens_needed[0]
        await q.edit_message_text(
            f"🔑 *API ключи* (1/{len(tokens_needed)})\n\n*{first}*\n_{platform['labels'][first]}_",
            parse_mode="Markdown"
        )
        return ENTERING_TOKENS
    else:
        return await do_generate(update, context, from_query=True)


async def token_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    platform_key = context.user_data["platform"]
    platform = PLATFORMS[platform_key]
    tokens_needed = platform["tokens"]
    idx = context.user_data["token_index"]
    context.user_data["tokens"][tokens_needed[idx]] = update.message.text.strip()
    next_idx = idx + 1
    context.user_data["token_index"] = next_idx

    if next_idx < len(tokens_needed):
        next_key = tokens_needed[next_idx]
        await update.message.reply_text(
            f"✅ `{tokens_needed[idx]}` сохранён!\n\n"
            f"🔑 *{next_idx+1}/{len(tokens_needed)}:*\n\n*{next_key}*\n_{platform['labels'][next_key]}_",
            parse_mode="Markdown"
        )
        return ENTERING_TOKENS
    else:
        return await do_generate(update, context)


# ════════════════════════════════════════════════════════════════════════════
#  GENERATION
# ════════════════════════════════════════════════════════════════════════════

async def do_generate(update: Update, context: ContextTypes.DEFAULT_TYPE, from_query=False):
    target = update.callback_query.message if from_query else update.message

    niche_key     = context.user_data.get("niche", "custom")
    platform_key  = context.user_data.get("platform", "telegram")
    business_info = context.user_data.get("business_info", "")
    features      = context.user_data.get("selected_features", [])
    tokens        = context.user_data.get("tokens", {})
    niche_research= context.user_data.get("niche_research", "")
    photo_desc    = context.user_data.get("photo_desc", "")

    # RAG
    similar = get_similar(niche_key, features)
    rag_context = ""
    if similar:
        rag_context = "Примеры похожих ботов из базы:\n"
        for s in similar:
            rag_context += f"- Бизнес: {s['info'][:100]}, Функции: {', '.join(s['features'])}\n"

    msg = await target.reply_text(
        "🚀 *Генерирую бота...*\n\n"
        f"{'🧠 Использую опыт из базы (RAG)' if similar else '⚙️ Первая генерация в этой нише'}\n"
        "⏳ 20-40 секунд ☕",
        parse_mode="Markdown"
    )

    try:
        code_files = await call_groq(
            niche_key, platform_key, business_info,
            features, tokens, niche_research, photo_desc, rag_context
        )

        save_generation(niche_key, platform_key, business_info, features, code_files)
        context.user_data["last_generation"] = {
            "niche_key": niche_key, "platform_key": platform_key,
            "business_info": business_info, "features": features,
            "tokens": tokens, "code_files": code_files,
        }

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for fname, content in code_files.items():
                zf.writestr(fname, content)
        zip_buf.seek(0)

        await msg.delete()

        niche_data = NICHES[niche_key]
        platform   = PLATFORMS[platform_key]
        await target.reply_text(build_summary(niche_data, platform, business_info, features, code_files), parse_mode="Markdown")
        await target.reply_document(
            document=zip_buf,
            filename=f"bot_{niche_key}_{platform_key}.zip",
            caption=f"📦 {niche_data['emoji']} {niche_data['name']} → {platform['name']}"
        )
        await target.reply_text("✨ *Что дальше?*", parse_mode="Markdown",
                                 reply_markup=after_gen_keyboard(niche_key))

    except Exception as e:
        logger.error(f"Generation error: {e}", exc_info=True)
        await msg.edit_text(f"❌ Ошибка: `{str(e)[:300]}`\n\nПопробуй /start", parse_mode="Markdown")

    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════════════════
#  ITERATION
# ════════════════════════════════════════════════════════════════════════════

async def iterate_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not context.user_data.get("last_generation"):
        await q.edit_message_text("❌ Нет последней генерации. /start")
        return ConversationHandler.END

    await q.edit_message_text(
        "🔧 *Доработка бота*\n\n"
        "Напиши что изменить или добавить:\n\n"
        "_Примеры:_\n"
        "* «Добавь оплату Kaspi»\n"
        "* «Сделай меню с фото»\n"
        "* «Переведи на казахский»\n"
        "* «Добавь напоминание за день»",
        parse_mode="Markdown"
    )
    return ITERATING


async def iterate_process(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_request = update.message.text
    last = context.user_data.get("last_generation", {})

    msg = await update.message.reply_text("🔧 *Дорабатываю...*", parse_mode="Markdown")

    try:
        client = Groq(api_key=GROQ_API_KEY)
        prev_code = last.get("code_files", {}).get("bot.py", "")[:3000]

        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": (
                    "Ты - Senior Python разработчик. Дорабатываешь чатбота. "
                    "Отвечай ТОЛЬКО валидным JSON: {\"files\": {\"bot.py\": \"...полный код...\", ...}} "
                    "Возвращай ПОЛНЫЙ файл целиком, не только изменения."
                )},
                {"role": "user", "content": (
                    f"Бизнес: {last.get('business_info','')[:300]}\n"
                    f"Платформа: {last.get('platform_key','telegram')}\n"
                    f"Текущий код:\n{prev_code}\n\n"
                    f"Изменение: {user_request}\n\n"
                    "Верни полный обновлённый код в JSON."
                )}
            ],
            temperature=0.15,
            max_tokens=8000,
        )

        code_files = parse_groq_json(resp.choices[0].message.content.strip())
        context.user_data["last_generation"]["code_files"] = code_files
        save_generation(
            last.get("niche_key", "custom"), last.get("platform_key", "telegram"),
            f"[ИТЕРАЦИЯ] {user_request}", last.get("features", []), code_files
        )

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for fname, content in code_files.items():
                zf.writestr(fname, content)
        zip_buf.seek(0)

        await msg.delete()
        await update.message.reply_text(
            f"✅ *Готово!*\n\n🔧 _{user_request}_",
            parse_mode="Markdown"
        )
        await update.message.reply_document(document=zip_buf, filename="bot_updated.zip", caption="📦 Обновлённый бот")
        await update.message.reply_text(
            "Ещё доработать?",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔧 Ещё", callback_data="iterate"),
                 InlineKeyboardButton("🔄 Новый", callback_data="restart")]
            ])
        )

    except Exception as e:
        logger.error(f"Iterate error: {e}", exc_info=True)
        await msg.edit_text(f"❌ Ошибка: {e}")

    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════════════════
#  GROQ CORE
# ════════════════════════════════════════════════════════════════════════════

async def call_groq(niche_key, platform_key, business_info, features, tokens, niche_research, photo_desc, rag_context=""):
    client = Groq(api_key=GROQ_API_KEY)
    niche_info    = NICHES[niche_key]
    features_desc = "\n".join([f"- {FEATURE_MAP.get(f, f)}" for f in features]) if features else "- базовый информационный бот"
    tokens_str    = "\n".join([f"{k}={v}" for k, v in tokens.items()]) if tokens else "-"

    system = f"""Ты - Senior Python разработчик с 10+ лет опыта создания чатботов для бизнеса в СНГ.

ТРЕБОВАНИЯ:
1. Код работает БЕЗ изменений после pip install + .env
2. Никаких заглушек и TODO - только реальный рабочий код
3. Красивый UX: эмодзи, понятные сообщения
4. Обработка всех edge cases + логирование
5. Комментарии на русском
6. .env.example с реальными примерами
7. README.md с инструкцией

{PLATFORM_HINTS.get(platform_key, '')}

КАЗАХСТАНСКАЯ СПЕЦИФИКА:
- Kaspi QR для оплаты (самый популярный способ)
- 2GIS для геолокации
- Цены в тенге (₸)

Отвечай СТРОГО JSON без markdown:
{{"files": {{"bot.py": "...код...", "requirements.txt": "...", ".env.example": "...", "README.md": "..."}}}}"""

    user_msg = (
        f"Создай профессионального чатбота:\n\n"
        f"БИЗНЕС:\nНиша: {niche_info['emoji']} {niche_info['name']}\n"
        f"Описание: {business_info}\n"
        f"{f'Стиль бренда: {photo_desc}' if photo_desc else ''}\n\n"
        f"ФУНКЦИИ (реализуй все полностью):\n{features_desc}\n\n"
        f"ПЛАТФОРМА: {PLATFORMS[platform_key]['name']}\n"
        f"ТОКЕНЫ: {tokens_str}\n\n"
        f"{f'ИССЛЕДОВАНИЕ НИШИ:{chr(10)}{niche_research[:1200]}' if niche_research else ''}\n\n"
        f"{f'ОПЫТ ИЗ БАЗЫ (используй как референс):{chr(10)}{rag_context}' if rag_context else ''}"
    )

    resp = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user_msg}],
        temperature=0.12,
        max_tokens=8000,
    )
    return parse_groq_json(resp.choices[0].message.content.strip())


def parse_groq_json(raw: str) -> dict:
    raw = re.sub(r'```json\s*', '', raw)
    raw = re.sub(r'```\s*', '', raw).strip()
    for attempt in [raw, (re.search(r'(\{[\s\S]*\})', raw, re.DOTALL) or type('', (), {'group': lambda *a: None})()).group(1)]:
        if not attempt:
            continue
        try:
            data = json.loads(attempt)
            return data.get("files", {"bot.py": attempt})
        except Exception:
            pass
    try:
        clean = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', raw)
        data = json.loads(clean)
        return data.get("files", {"bot.py": raw})
    except Exception:
        pass
    return {"bot.py": raw, "README.md": "# Бот\n\nЗапусти: `python bot.py`"}


async def analyze_photo(photo_bytes: bytes) -> str:
    try:
        client = Groq(api_key=GROQ_API_KEY)
        b64 = base64.b64encode(photo_bytes).decode()
        resp = client.chat.completions.create(
            model="meta-llama/llama-4-scout-17b-16e-instruct",
            messages=[{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": "Опиши стиль, цвета и концепцию бренда в 1-2 предложениях (на русском)."}
            ]}],
            max_tokens=150,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Photo error: {e}")
        return ""


def build_summary(niche_data, platform, business_info, features, code_files):
    files_list = "\n".join([f"  `{f}`" for f in code_files.keys()])
    feats_list = "\n".join([f"  ✅ {FEATURE_MAP.get(f, f)[:50]}" for f in features]) if features else "  базовый функционал"
    preview = business_info[:80] + "..." if len(business_info) > 80 else business_info
    return (
        f"✅ *Бот создан!*\n\n"
        f"{niche_data['emoji']} *{niche_data['name']}* → {platform['emoji']} {platform['name']}\n"
        f"📝 _{preview}_\n\n"
        f"🎯 *Функции:*\n{feats_list}\n\n"
        f"📁 *Файлы:*\n{files_list}\n\n"
        f"🚀 *Запуск:*\n```\npip install -r requirements.txt\ncp .env.example .env\npython bot.py\n```"
    )


# ════════════════════════════════════════════════════════════════════════════
#  WEB SEARCH
# ════════════════════════════════════════════════════════════════════════════

async def web_search(query: str) -> str | None:
    if not TAVILY_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post("https://api.tavily.com/search", json={
                "api_key": TAVILY_API_KEY, "query": query,
                "max_results": 5, "search_depth": "advanced", "include_answer": True,
            })
            data = resp.json()
        parts = []
        if data.get("answer"):
            parts.append(f"💡 *Краткий ответ:*\n{data['answer']}\n")
        for i, r in enumerate(data.get("results", [])[:4], 1):
            parts.append(f"*{i}. {r.get('title','')}*\n{r.get('content','')[:300]}\n🔗 {r.get('url','')}")
        return "\n\n".join(parts)
    except Exception as e:
        logger.error(f"Search error: {e}")
        return None


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = " ".join(context.args)
    if not query:
        await update.message.reply_text("🔍 `/search запрос`", parse_mode="Markdown")
        return
    msg = await update.message.reply_text(f"🔍 Ищу: *{query}*...", parse_mode="Markdown")
    result = await web_search(query)
    await msg.edit_text(result or "😕 Ничего не найдено.", parse_mode="Markdown", disable_web_page_preview=True)


async def ask_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question = " ".join(context.args)
    if not question:
        await update.message.reply_text("💬 `/ask вопрос`", parse_mode="Markdown")
        return
    msg = await update.message.reply_text("🤔 Думаю...", parse_mode="Markdown")
    search_ctx = ""
    if TAVILY_API_KEY:
        await msg.edit_text("🔍 Ищу...")
        search_ctx = await web_search(question) or ""
    await msg.edit_text("💬 Формирую ответ...")
    try:
        client = Groq(api_key=GROQ_API_KEY)
        user_msg = f"Вопрос: {question}"
        if search_ctx:
            user_msg += f"\n\nАктуальная информация:\n{search_ctx}"
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": "Эксперт по чатботам и автоматизации бизнеса в Казахстане. Отвечай чётко, на русском."},
                {"role": "user", "content": user_msg}
            ],
            temperature=0.4, max_tokens=1500
        )
        note = "\n\n🌐 _На основе актуальных данных_" if search_ctx else ""
        await msg.edit_text(f"💬 *Ответ:*\n\n{resp.choices[0].message.content}{note}", parse_mode="Markdown")
    except Exception as e:
        await msg.edit_text(f"❌ {e}")


async def analyze_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = " ".join(context.args)
    if not query:
        await update.message.reply_text("📊 `/analyze название бизнеса`", parse_mode="Markdown")
        return
    msg = await update.message.reply_text("📊 Анализирую...", parse_mode="Markdown")
    combined = ""
    if TAVILY_API_KEY:
        s1 = await web_search(f"{query} отзывы услуги") or ""
        s2 = await web_search(f"{query} chatbot automation") or ""
        combined = s1 + "\n" + s2
    await msg.edit_text("🤖 Генерирую рекомендации...")
    try:
        client = Groq(api_key=GROQ_API_KEY)
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": "Бизнес-консультант по автоматизации. Конкретные рекомендации для рынка Казахстана."},
                {"role": "user", "content": f"Бизнес: {query}\n{combined[:2000]}\n\n1. Тип бизнеса\n2. Топ-5 функций чатбота\n3. ROI\n4. План внедрения"}
            ],
            temperature=0.3, max_tokens=1500
        )
        await msg.edit_text(f"📊 *{query}*\n\n{resp.choices[0].message.content}", parse_mode="Markdown")
    except Exception as e:
        await msg.edit_text(f"❌ {e}")


async def history_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    history = get_history(limit=10)
    if not history:
        await update.message.reply_text("📋 История пуста. Создай первого бота! /start")
        return
    text = "📋 *История генераций:*\n\n"
    for i, h in enumerate(history, 1):
        niche_name = NICHES.get(h["niche"], {}).get("name", h["niche"])
        feats = json.loads(h["features"]) if h["features"] else []
        date = h["created_at"][:16]
        text += f"*{i}.* {niche_name} → {h['platform']}\n   📅 {date} | 🎯 {len(feats)} функций\n\n"
    await update.message.reply_text(text, parse_mode="Markdown")


async def my_history_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    history = get_history(limit=10)
    if not history:
        await q.edit_message_text("📋 История пуста.")
        return
    text = "📋 *История:*\n\n"
    for i, h in enumerate(history, 1):
        niche_name = NICHES.get(h["niche"], {}).get("name", h["niche"])
        feats = json.loads(h["features"]) if h["features"] else []
        date = h["created_at"][:16]
        text += f"*{i}.* {niche_name} → {h['platform']}\n   📅 {date} | 🎯 {len(feats)} функций\n\n"
    await q.edit_message_text(text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔄 Новый бот", callback_data="restart")]]))


async def restart_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    context.user_data.clear()
    context.user_data["selected_features"] = []
    return await start(update, context)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("❌ Отменено. /start")
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════════════════
#  RENDER WEBHOOK
# ════════════════════════════════════════════════════════════════════════════

async def health(request):
    return web.Response(text="OK")


async def webhook_handler(request):
    ptb = request.app["ptb_app"]
    data = await request.json()
    update = Update.de_json(data, ptb.bot)
    await ptb.process_update(update)
    return web.Response(text="ok")


async def on_startup(aio_app: web.Application):
    init_db()
    ptb = aio_app["ptb_app"]
    await ptb.initialize()
    await ptb.bot.set_webhook(url=f"{WEBHOOK_URL}/webhook", allowed_updates=Update.ALL_TYPES)
    await ptb.start()
    logger.info(f"✅ Webhook: {WEBHOOK_URL}/webhook")


async def on_shutdown(aio_app: web.Application):
    ptb = aio_app["ptb_app"]
    await ptb.bot.delete_webhook()
    await ptb.stop()
    await ptb.shutdown()


# ════════════════════════════════════════════════════════════════════════════
#  MAIN
# ════════════════════════════════════════════════════════════════════════════

def build_ptb_app():
    if not TELEGRAM_BOT_TOKEN: raise ValueError("TELEGRAM_BOT_TOKEN не задан")
    if not GROQ_API_KEY:       raise ValueError("GROQ_API_KEY не задан")

    updater_mode = not WEBHOOK_URL or WEBHOOK_URL == "https://your-app.onrender.com"
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build() if updater_mode else Application.builder().token(TELEGRAM_BOT_TOKEN).updater(None).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CallbackQueryHandler(restart_handler, pattern="^restart$"),
        ],
        states={
            CHOOSING_NICHE:         [CallbackQueryHandler(niche_chosen,       pattern="^niche_")],
            CHOOSING_PLATFORM:      [CallbackQueryHandler(platform_chosen,    pattern="^platform_")],
            ENTERING_BUSINESS_INFO: [MessageHandler(filters.TEXT & ~filters.COMMAND, business_info_received)],
            UPLOADING_PHOTO:        [
                MessageHandler(filters.PHOTO, photo_received),
                CallbackQueryHandler(skip_photo, pattern="^skip_photo$"),
            ],
            ENTERING_FEATURES:      [
                CallbackQueryHandler(feature_toggle,  pattern="^feat_"),
                CallbackQueryHandler(features_done,   pattern="^features_done$"),
            ],
            ENTERING_TOKENS:        [MessageHandler(filters.TEXT & ~filters.COMMAND, token_received)],
            ITERATING:              [MessageHandler(filters.TEXT & ~filters.COMMAND, iterate_process)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        per_user=True, allow_reentry=True,
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("search",  search_command))
    app.add_handler(CommandHandler("ask",     ask_command))
    app.add_handler(CommandHandler("analyze", analyze_command))
    app.add_handler(CommandHandler("history", history_command))
    app.add_handler(CallbackQueryHandler(my_history_callback, pattern="^my_history$"))
    app.add_handler(CallbackQueryHandler(iterate_start,       pattern="^iterate$"))

    return app


def main():
    # Если WEBHOOK_URL не задан - polling для локального теста
    if not WEBHOOK_URL or WEBHOOK_URL == "https://your-app.onrender.com":
        logger.info("🔄 Режим: POLLING (локальный тест)")
        init_db()
        ptb = build_ptb_app()
        ptb.run_polling(allowed_updates=Update.ALL_TYPES)
    else:
        logger.info(f"🌐 Режим: WEBHOOK → {WEBHOOK_URL}")
        aio_app = web.Application()
        aio_app["ptb_app"] = build_ptb_app()
        aio_app.router.add_get("/",         health)
        aio_app.router.add_get("/health",   health)
        aio_app.router.add_post("/webhook", webhook_handler)
        aio_app.on_startup.append(on_startup)
        aio_app.on_shutdown.append(on_shutdown)
        port = int(os.getenv("PORT", 8080))
        logger.info(f"🚀 AI Bot Architect → port {port}")
        web.run_app(aio_app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
