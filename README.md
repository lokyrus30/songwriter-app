# Генератор текстов песен

Приложение на Python + Streamlit для генерации текстов песен через OpenAI-совместимые API. Основной провайдер — DeepSeek Flash; при ошибке автоматически используются бесплатные fallback-провайдеры OpenRouter, Gemini и Groq. Пользователь получает ровно два варианта текста, разделённые строкой `---`, без пояснений и разметки для Suno.

## Возможности

- Два пути ввода: свободный текст и бриф по пунктам (тема, настроение, сезон/погода, жанр, сцена, герой, движение, детали, запрещённые слова).
- Ровно два варианта текста с разделителем `---`, без разметки Suno и пояснений.
- Поддержка запрещённых слов и категорий-«нет»: отключённая категория игнорируется и проверяется валидатором.
- Локальный валидатор формата, запретов, повторов и автоповтор до 3 попыток генерации.
- Режим «Уточнить»: точечная правка одного или обоих вариантов, свободный запрос, поля по пунктам и быстрые чипы.
- История версий в SQLite: откат последнего изменения и восстановление выбранной версии из истории.
- Локальная проверка на n-граммы по демо-базе `known_lyrics_demo.json` с дисклеймером в интерфейсе.
- Автоматический fallback провайдеров: DeepSeek → OpenRouter → Gemini → Groq. Ключи можно задать в переменных окружения или в сайдбаре (хранятся только в памяти сессии).

## Экспорт

- **TXT** — отдельно для каждого варианта; метаданные (дата, бриф, версия) добавляются только по галочке.
- **Markdown** — оба варианта с заголовками и разделителем.
- **JSON** — оба варианта и метаданные; историю версий можно скачать отдельной кнопкой.
- **ZIP** — `variant_1.txt`, `variant_2.txt` (если есть), `both.md`, `export.json` (с историей).
- API-ключи и другие секреты в экспорт не попадают.

## Структура проекта

- `app.py` — Streamlit-интерфейс: ввод брифа, генерация, уточнение, история версий и откат.
- `providers.py` — конфигурация провайдеров и автоматический fallback DeepSeek → OpenRouter → Gemini → Groq.
- `exporter.py` — экспорт текстов в TXT, Markdown, JSON и ZIP.
- `prompts.py` — системные промпты генерации и точечной правки.
- `validator.py` — валидатор формата, запретов, локальности правок и n-грамм; сборка брифа и запроса на правку.
- `db.py` — работа с SQLite: сессии, версии текстов, правки.
- `known_lyrics_demo.json` — локальная демо-база коротких фрагментов для проверки n-грамм.
- `test_*.py` — тесты (валидатор, БД, уточнение, плагиат, категории, чипы, провайдеры).
- `requirements.txt` — зависимости (`streamlit`, `openai`).
- `AGENT_RULES.md` — правила проекта и этапность.
- `.gitignore` — исключения для локальных файлов и секретов.

## Требования

- Python 3.10+.
- Действующий ключ хотя бы одного провайдера: DeepSeek, OpenRouter, Gemini или Groq.

## Установка и локальный запуск

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

export DEEPSEEK_API_KEY="ваш-ключ"
# бесплатные fallback-провайдеры (опционально):
export OPENROUTER_API_KEY="ваш-ключ"
export GEMINI_API_KEY="ваш-ключ"
export GROQ_API_KEY="ваш-ключ"
# опционально модели:
export DEEPSEEK_MODEL="deepseek-flash"
export OPENROUTER_MODEL="deepseek/deepseek-r1:free"
export GEMINI_MODEL="gemini-2.0-flash"
export GROQ_MODEL="llama-3.3-70b-versatile"

streamlit run app.py
```

Для Windows в PowerShell переменные задаются так:

```powershell
$env:DEEPSEEK_API_KEY="ваш-ключ"
$env:OPENROUTER_API_KEY="ваш-ключ"
$env:GEMINI_API_KEY="ваш-ключ"
$env:GROQ_API_KEY="ваш-ключ"
```

## Переменные окружения

| Переменная | Обязательна | Описание |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | Нет, если есть другой ключ | Ключ DeepSeek API (основной провайдер). |
| `OPENROUTER_API_KEY` | Нет, если есть другой ключ | Ключ OpenRouter (бесплатный fallback). |
| `GEMINI_API_KEY` | Нет, если есть другой ключ | Ключ Gemini (бесплатный fallback). |
| `GROQ_API_KEY` | Нет, если есть другой ключ | Ключ Groq (бесплатный fallback). |
| `DEEPSEEK_MODEL` | Нет | Модель, по умолчанию `deepseek-flash`. |
| `OPENROUTER_MODEL` | Нет | Модель, по умолчанию `deepseek/deepseek-r1:free`. |
| `GEMINI_MODEL` | Нет | Модель, по умолчанию `gemini-2.0-flash`. |
| `GROQ_MODEL` | Нет | Модель, по умолчанию `llama-3.3-70b-versatile`. |
| `SQLITE_DB_PATH` | Нет | Путь к файлу SQLite, по умолчанию `songwriter.db`. |

Нужен хотя бы один из API-ключей. Порядок fallback: DeepSeek → OpenRouter → Gemini → Groq.

OpenRouter даёт бесплатные модели с суффиксом `:free`. Ключ берётся на https://openrouter.ai/keys, модель по умолчанию — `deepseek/deepseek-r1:free`; её можно переопределить через `OPENROUTER_MODEL`.

## Тесты

```bash
python -m unittest discover -v
```

или конкретные файлы:

```bash
python -m unittest -v test_validator test_db test_refine test_plagiarism test_quality test_categories test_chips test_providers
```

## Ограничения и дисклеймеры

- Проверка на плагиат локальная (по демо-базе n-грамм), не является юридической гарантией отсутствия совпадений.
- Для работы нужен доступ к API хотя бы одного провайдера и действующий ключ.
- История версий хранится в локальном файле SQLite; при его удалении история теряется.
- Ключи и токены не должны попадать в репозиторий: используйте переменные окружения или Secrets.

## Деплой на Streamlit Community Cloud

1. Запушьте репозиторий на GitHub (файлы `.env`, `*.db` и личные ключи не должны быть в коммите).
2. В Streamlit Community Cloud создайте приложение, выберите ветку и точку входа `app.py`.
3. В Advanced settings выберите Python 3.12 (или 3.13).
4. Откройте Secrets и добавьте ключи в TOML-формате:

   ```toml
   DEEPSEEK_API_KEY = "ваш-ключ"
   OPENROUTER_API_KEY = "ваш-ключ"
   GEMINI_API_KEY = "ваш-ключ"
   GROQ_API_KEY = "ваш-ключ"
   # опционально модели:
   DEEPSEEK_MODEL = "deepseek-flash"
   OPENROUTER_MODEL = "deepseek/deepseek-r1:free"
   GEMINI_MODEL = "gemini-2.0-flash"
   GROQ_MODEL = "llama-3.3-70b-versatile"
   ```

5. Сохраните Secrets и задеплойте приложение. Зависимости устанавливаются из `requirements.txt`. Ключи из Secrets читаются через `st.secrets` (функция `get_secret`), поэтому поля в сайдбаре можно оставить пустыми. Для бесплатного запасного пути достаточно задать `OPENROUTER_API_KEY`, `GEMINI_API_KEY` и/или `GROQ_API_KEY`. Ключи также можно вводить в сайдбаре — они не записываются на диск.
