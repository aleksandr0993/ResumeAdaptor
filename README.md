# ResumeAdaptor

Адаптер резюме под вакансии в сфере Data Science / Machine Learning.

Анализирует описание вакансии, подгоняет резюме под требования (цель 70–80% покрытия), генерирует сопроводительное письмо и после подтверждения отправляет отклик через API hh.ru.

## Возможности (MVP)

- Импорт подтверждённого опыта из hh.ru, GitHub, старых резюме (PDF/DOCX), интерактивных Q&A
- Анализ вакансии (hh.ru URL/ID или текстовый файл)
- Матчинг навыков с целевым покрытием 70–80%
- Адаптация резюме: вплетение навыков в блоки опыта
- Генерация сопроводительного письма
- Gap-план: пет-проекты для закрытия недостающих навыков до собеседования
- PDF-экспорт резюме
- Отправка отклика на hh.ru с ручным подтверждением

## Установка

```bash
cd ResumeAdaptor
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Заполните OPENAI_API_KEY, HH_CLIENT_ID, HH_CLIENT_SECRET, GITHUB_USERNAME
```

### WeasyPrint (PDF)

На macOS может потребоваться:

```bash
brew install pango gdk-pixbuf libffi
```

## Настройка hh.ru API

1. Зарегистрируйте приложение на [dev.hh.ru](https://dev.hh.ru/admin)
2. Укажите Redirect URI: `http://localhost:8765/callback`
3. Скопируйте `Client ID` и `Client Secret` в `.env`
4. Авторизуйтесь:

```bash
python cli.py auth
```

## Быстрый старт

```bash
# 1. Импорт опыта
python cli.py ingest hh              # резюме с hh.ru
python cli.py ingest github          # проекты с GitHub
python cli.py ingest file:old.pdf    # старое резюме
python cli.py ingest qa              # уточняющие вопросы

# 2. Просмотр базы
python cli.py show-kb

# 3. Анализ вакансии
python cli.py analyze https://hh.ru/vacancy/12345678
# или
python cli.py analyze vacancy.txt

# 4. Адаптация + письмо + PDF + gap-план
python cli.py tailor https://hh.ru/vacancy/12345678
# Запомните Application ID из вывода

# 5. Предпросмотр и отправка
python cli.py apply 20260710-abc12345
```

## Структура проекта

```
core/
  models.py           # Pydantic-модели
  knowledge_base.py   # YAML база опыта
  vacancy.py          # загрузка вакансий
  matcher.py          # матчинг навыков
  tailor.py           # адаптация резюме (LLM)
  cover_letter.py     # сопроводительное письмо
  gap_plan.py         # план пет-проектов
  ingest/             # импорт источников
  hh/                 # OAuth + API hh.ru
  render/pdf.py       # PDF через WeasyPrint
cli.py                # CLI (Typer)
data/                 # личные данные (в .gitignore)
templates/            # HTML-шаблон резюме
```

## Переменные окружения

| Переменная | Описание |
|---|---|
| `OPENAI_API_KEY` | Ключ OpenAI API |
| `OPENAI_MODEL` | Модель (по умолчанию `gpt-4o-mini`) |
| `HH_CLIENT_ID` | Client ID приложения hh.ru |
| `HH_CLIENT_SECRET` | Client Secret hh.ru |
| `HH_REDIRECT_URI` | OAuth redirect (по умолчанию localhost:8765) |
| `GITHUB_TOKEN` | Токен GitHub (опционально, для приватных репо) |
| `GITHUB_USERNAME` | Имя пользователя GitHub |

## Ограничения hh.ru API

- Вакансии с обязательным тестом (`test_required`) — отклик через API недоступен
- Обновление резюме требует OAuth-авторизации соискателя
- Лимиты API hh.ru применяются согласно документации

## Следующие этапы

- FastAPI веб-сервис
- Telegram-бот
- Браузерное расширение для hh.ru

## Лицензия

MIT
