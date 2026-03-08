# 🤖 AI Business Bot Architect — Private Edition

Telegram бот-генератор профессиональных чатботов для любого бизнеса.
SQLite • RAG • Итерации • История генераций • Render Webhook

---

## 🚀 Быстрый старт

### 1. Установка
```bash
pip install -r requirements.txt
```

### 2. Настройка
```bash
cp .env.example .env
```

Заполни `.env`:
```
TELEGRAM_BOT_TOKEN=твой_токен
GROQ_API_KEY=твой_ключ
WEBHOOK_URL=https://your-app.onrender.com
TAVILY_API_KEY=опционально
```

### 3. Запуск
```bash
python bot_final.py
```

---

## 💡 Как пользоваться

1. `/start` — выбери нишу (12 вариантов)
2. Выбери платформу (Telegram / WhatsApp / оба)
3. Опиши бизнес подробно
4. Загрузи логотип (необязательно)
5. Выбери функции
6. Введи API ключи
7. Получи ZIP с готовым кодом 🎉

---

## 🔧 Команды

| Команда | Описание |
|---------|----------|
| `/start` | Создать нового бота |
| `/history` | История генераций |
| `/search запрос` | Поиск в интернете |
| `/ask вопрос` | Вопрос с AI |
| `/analyze бизнес` | Анализ бизнеса |
| `/cancel` | Отмена |

---

## 🧠 RAG система

Каждая генерация сохраняется в SQLite.
При следующей генерации в той же нише бот находит похожие прошлые боты
и использует их как пример — качество растёт со временем.

---

## 🔧 Итеративная доработка

После генерации нажми «Доработать» и напиши что изменить:
- «Добавь оплату Kaspi»
- «Переведи на казахский»
- «Сделай меню с фото»

---

## 🚀 Деплой на Render

1. Загрузи на GitHub
2. Render → New Web Service
3. Build: `pip install -r requirements.txt`
4. Start: `python bot_final.py`
5. Добавь env переменные
6. После деплоя вставь URL в `WEBHOOK_URL`
7. UptimeRobot → пингуй `/health` каждые 5 мин

---

## 📁 Структура

```
bot_final.py      — основной файл
requirements.txt  — зависимости
Procfile          — для Render
.env.example      — шаблон конфига
architect.db      — SQLite база (создаётся автоматически)
```
