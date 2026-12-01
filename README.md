# ResumeAdaptor

Адаптер резюме под вакансии в сфере Data Science / Machine Learning.

Анализирует технические требования вакансии, показывает подтверждённое соответствие отдельно от упоминаний, приоритизирует существующие навыки в резюме и после подтверждения отправляет отклик через API hh.ru.

## Возможности (MVP)

- Импорт заявленного опыта и упоминаний из hh.ru, GitHub, старых резюме (PDF/DOCX), интерактивных Q&A
- Анализ вакансии (hh.ru URL/ID или текстовый файл)
- Матчинг по подтверждённым требованиям без искусственного достижения целевого процента
- Адаптация резюме: приоритизация исходных фактов без дописывания навыков и достижений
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

## Как считается соответствие (v2)

- verified: независимая практическая проверка с указанным уровнем и ссылкой на проверенный артефакт; если вакансия требует стаж или коммерческий опыт, необходимо отдельно подтверждённое свидетельство.
- partial: проверка не закрывает требуемый уровень/стаж либо выполнена с AI. Это не полное соответствие.
- declared: явное утверждение в резюме hh.ru или ручная самооценка, без независимой проверки.
- mentioned: README, GitHub, автоматическое извлечение из резюме/Q&A, текстовое упоминание. Это не доказательство способности, даже при старом confirmed=true.
- unknown: недостаточно сведений, не означает отсутствие навыка.

Подтверждённое покрытие — взвешенная доля verified (must-have весит 2, nice-to-have 1). Покрытие сведениями — отдельный показатель наличия записей, не вероятность найма. Пробелы, будущие проекты, нечёткие совпадения и самооценки не увеличивают подтверждённое покрытие. Дубликаты и точные алиасы объединяются, сохраняются более строгие ограничения. Уровень без оценки — unknown; при противоречивых оценках используется нижний подтверждённый уровень.

Для записи уже состоявшейся человеческой проверки (не для произвольного повышения уровня):

~~~bash
python cli.py record-assessment Python intermediate --mode independent --reference assessment-S0-01 --description "Проверенная задача, выполненная без AI; проверяющий и результат указаны в артефакте"
python cli.py record-assessment Docker beginner --mode ai_assisted --reference assessment-docker-01 --description "Результат с AI, самостоятельно не проверен"
python cli.py record-work-evidence Python --years 2 --commercial --reference work-review-01 --description "Проверены роль, задачи и длительность"
~~~

Команды записывают предоставленные человеком результаты, не проверяют внешние ссылки автоматически. Не вводите фиктивные результаты. Существующую YAML-базу не нужно удалять: старые флаги и уровни не считаются доказательством. Старые заявки (coverage_version отсутствует или равна 1) необходимо пересоздать через tailor; отправка блокируется. Автоматическое извлечение требований LLM не гарантирует полноту: проверьте контекст и альтернативные требования вручную. Показатель относится только к извлечённым техническим требованиям, а не к вероятности получить оффер.

Регрессионные тесты: python -m unittest discover -s tests -v

## Vacancy Engineering Lab / Skill Atlas

Локальный цикл проверки пробелов: `python cli.py lab start`, `lab next`, `lab submit`, `lab review`, `lab confirm`, `lab status`. Три роли, S0–S5, четыре режима работы, версионированный JSON-обмен и автономный браузерный bridge. См. [инструкцию и ограничения](docs/lab-integration.md). Существующий hosted Skill Atlas не изменён.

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
