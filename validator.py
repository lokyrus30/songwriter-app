import difflib
import json
import os
import re
from pathlib import Path

_SEPARATOR_RE = re.compile(r"^\s*---\s*$", re.MULTILINE)

_FORBIDDEN_MARKUP = [
    (re.compile(r"\[verse\]", re.IGNORECASE), "[Verse]"),
    (re.compile(r"\[chorus\]", re.IGNORECASE), "[Chorus]"),
    (re.compile(r"\[bridge\]", re.IGNORECASE), "[Bridge]"),
    (re.compile(r"\bstyle\s*:", re.IGNORECASE), "Style:"),
    (re.compile(r"\bprompt\b", re.IGNORECASE), "prompt"),
    (re.compile(r"\bbpm\b", re.IGNORECASE), "BPM"),
    (re.compile(r"\binstrumental\b", re.IGNORECASE), "Instrumental"),
]

_HEADING_RE = re.compile(
    r"(?mi)^\s*(?:вариант\s*[12]|вот\s+текст|изменено|было|стало|куплет(?:\s+\d+)?|припев)\s*[:.\-—]?\s*$"
)

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)

STRUCTURED_FIELDS = (
    "Тема",
    "Настроение",
    "Сезон/погода",
    "Время суток",
    "Жанр",
    "Сцена",
    "Герой",
    "Движение",
    "Детали",
    "Запрещённые слова",
)

REFINE_FIELDS = (
    "Что оставить",
    "Что заменить",
    "Что добавить",
    "Что убрать",
    "Сдвиг настроения",
    "Запреты",
)

CLICHE_PHRASES = (
    "огонь в глазах",
    "душа поёт",
    "в сердце боль",
    "разбитое сердце",
    "звёзды на небе",
    "улететь в небо",
    "время лечит",
    "слёзы по щекам",
    "боль утраты",
    "смысл жизни",
    "судьба зовёт",
    "мечты сбываются",
    "ангел хранитель",
    "бездна глаз",
    "море эмоций",
    "крылья за спиной",
    "пепел на губах",
    "ледяной дождь",
)

_NONE_MARKERS = {
    "нет",
    "ненужно",
    "-",
    "×",
    "x",
    "без",
    "неуказывать",
    "n/a",
}

CATEGORY_FORBIDDEN_WORDS = {
    "season_weather": [
        "осен",
        "зим",
        "весен",
        "летн",
        "осень",
        "зима",
        "весна",
        "лето",
        "дожд",
        "снег",
        "лист",
        "листопад",
        "мороз",
        "жара",
        "вьюг",
        "метел",
        "гроз",
        "туман",
        "зной",
        "стуж",
        "сезон",
        "погод",
    ],
    "time_of_day": [
        "утр",
        "утро",
        "утренн",
        "день",
        "дневн",
        "полдень",
        "вечер",
        "вечерн",
        "ночь",
        "ночн",
        "полночь",
        "рассвет",
        "закат",
        "сумерк",
        "заря",
    ],
    "scene": [
        "улиц",
        "остановк",
        "окн",
        "подъезд",
        "крыш",
        "парк",
        "дом",
        "квартир",
        "кафе",
        "бар",
        "дорог",
        "город",
        "вокзал",
        "поезд",
        "машин",
        "пляж",
        "лес",
        "мост",
        "двор",
        "балкон",
    ],
    "details": [
        "чашк",
        "чай",
        "кофе",
        "сигарет",
        "телефон",
        "зонт",
        "куртк",
        "шарф",
        "ключ",
        "письм",
        "бокал",
        "стакан",
        "батаре",
    ],
}

CATEGORY_DISPLAY_NAMES = {
    "season_weather": "сезон/погода",
    "time_of_day": "время суток",
    "scene": "сцена",
    "details": "детали",
}

FIELD_DISPLAY_NAMES = {
    "theme": "Тема",
    "mood": "Настроение",
    "season_weather": "Сезон/погода",
    "time_of_day": "Время суток",
    "genre": "Жанр",
    "scene": "Сцена",
    "hero": "Герой",
    "movement": "Движение",
    "details": "Детали",
    "forbidden_words": "Запрещённые слова",
}

_STRUCTURED_FIELD_ORDER = (
    "theme",
    "mood",
    "season_weather",
    "time_of_day",
    "genre",
    "scene",
    "hero",
    "movement",
    "details",
    "forbidden_words",
)

_FIELD_ALIASES = {
    "сезон": "season_weather",
    "сезонность": "season_weather",
    "погода": "season_weather",
    "сезон/погода": "season_weather",
    "время": "time_of_day",
    "время суток": "time_of_day",
    "сутки": "time_of_day",
    "сцена": "scene",
    "место": "scene",
    "локация": "scene",
    "детали": "details",
    "предметы": "details",
    "реквизит": "details",
    "жанр": "genre",
    "тема": "theme",
    "настроение": "mood",
    "герой": "hero",
    "движение": "movement",
    "запрещенные слова": "forbidden_words",
    "forbidden_words": "forbidden_words",
    "forbidden": "forbidden_words",
}


def _compact(value: str) -> str:
    return re.sub(r"\s+", "", value).lower()


def is_none_marker(value: str) -> bool:
    return _compact(value) in _NONE_MARKERS


def _parse_word_list(value: str) -> list[str]:
    words = []
    for part in re.split(r"[,;\n]+", value):
        word = part.strip().strip("\"'«»•-–—").strip()
        if word:
            words.append(word.lower())
    return words


def normalize_field_key(name: str) -> str:
    """Приводит название поля брифа или его алиас к каноническому ключу."""
    if not name:
        return ""
    normalized = name.strip().lower().replace("ё", "е")
    normalized = re.sub(r"\s+", " ", normalized)
    normalized = re.sub(r"\s*/\s*", "/", normalized).strip()
    if normalized in _FIELD_ALIASES:
        return _FIELD_ALIASES[normalized]
    if normalized in _STRUCTURED_FIELD_ORDER:
        return normalized
    return normalized


def build_brief(fields) -> str:
    """Формирует единый бриф из свободного текста или полей по пунктам."""
    if fields is None:
        return ""
    if isinstance(fields, str):
        return fields

    normalized_fields: dict[str, str] = {}
    for raw_key, raw_value in fields.items():
        canonical = normalize_field_key(str(raw_key))
        if canonical not in _STRUCTURED_FIELD_ORDER:
            continue
        value = str(raw_value or "").strip()
        if value:
            normalized_fields[canonical] = value

    lines = []
    for field in _STRUCTURED_FIELD_ORDER:
        value = normalized_fields.get(field, "").strip()
        if not value:
            continue
        display = FIELD_DISPLAY_NAMES[field]

        if field == "forbidden_words":
            if is_none_marker(value):
                continue
            words = _parse_word_list(value)
            if words:
                lines.append(f"{display}: " + ", ".join(words))
            continue

        if is_none_marker(value):
            lines.append(f"{display}: нет (запрещено)")
        else:
            lines.append(f"{display}: {value}")

    return "\n".join(lines)


def _parse_brief_fields(brief: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for line in brief.splitlines():
        if ":" not in line:
            continue
        raw_key, raw_value = line.split(":", 1)
        key = normalize_field_key(raw_key)
        if key in _STRUCTURED_FIELD_ORDER:
            parsed[key] = raw_value.strip()
    return parsed


def _field_marked_none(value: str) -> bool:
    return "(запрещено)" in value.lower() or is_none_marker(value)


def _override_tokens(
    fields: dict[str, str], marked_none: set[str]
) -> set[str]:
    parts = []
    theme = fields.get("theme", "")
    if theme and not _field_marked_none(theme):
        parts.append(theme)
    details = fields.get("details", "")
    if (
        details
        and "details" not in marked_none
        and not _field_marked_none(details)
    ):
        parts.append(details)
    if not parts:
        return set()
    normalized = " ".join(parts).lower().replace("ё", "е")
    return set(_WORD_RE.findall(normalized))


def check_forbidden_categories(text: str, brief: str) -> tuple[bool, str]:
    """Проверяет запреты всех категорий, отмеченных как «нет»."""
    fields = _parse_brief_fields(brief)
    marked_none = {
        category
        for category in CATEGORY_FORBIDDEN_WORDS
        if _field_marked_none(fields.get(category, ""))
    }
    if not marked_none:
        return True, "ok"

    override_tokens = _override_tokens(fields, marked_none)
    normalized_text = text.lower().replace("ё", "е")
    tokens = _WORD_RE.findall(normalized_text)

    for category, stems in CATEGORY_FORBIDDEN_WORDS.items():
        if category not in marked_none:
            continue
        display = CATEGORY_DISPLAY_NAMES.get(category, category)
        for token in tokens:
            matched_stem = next(
                (stem for stem in stems if token.startswith(stem)), None
            )
            if matched_stem is None:
                continue
            if any(
                override_token.startswith(matched_stem)
                for override_token in override_tokens
            ):
                continue
            return (
                False,
                f"нарушен запрет категории {display}: найдено '{token}'",
            )

    return True, "ok"


def _split_forbidden_items(chunk: str) -> list[str]:
    items = []
    for part in re.split(r"[,;\n]+", chunk):
        item = part.strip().strip("\"'«»•-–—").strip()
        item = re.sub(r"\s+", " ", item)
        if item:
            items.append(item.lower())
    return items


def extract_forbidden(brief: str) -> list[str]:
    """Извлекает запрещённые слова из строки «Запрещённые слова: ...»."""
    result: list[str] = []
    collecting = False
    for line in brief.splitlines():
        match = re.match(
            r"\s*запрещ[её]нные\s+слова\s*:(.*)$", line, re.IGNORECASE
        )
        if match:
            collecting = True
            result.extend(_split_forbidden_items(match.group(1)))
            continue
        if collecting:
            # Список может продолжаться на следующих строках.
            # Останавливаемся, если началось новое поле вида «Поле: ...».
            if re.match(r"\s*[^:\n]{1,60}:\s*\S", line):
                collecting = False
                continue
            if line.strip():
                result.extend(_split_forbidden_items(line))

    seen = set()
    unique = []
    for item in result:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_text = text.lower().replace("ё", "е")
    normalized_phrase = phrase.lower().replace("ё", "е")
    pattern = r"(?<!\w)" + re.escape(normalized_phrase) + r"(?!\w)"
    return re.search(pattern, normalized_text) is not None


def _jaccard(text_a: str, text_b: str) -> float:
    words_a = set(_WORD_RE.findall(text_a.lower()))
    words_b = set(_WORD_RE.findall(text_b.lower()))
    union = words_a | words_b
    if not union:
        return 0.0
    return len(words_a & words_b) / len(union)


def normalize_tokens(text: str) -> list[str]:
    """Приводит текст к нижнему регистру и разбивает на токены."""
    normalized = text.lower().replace("ё", "е")
    return _WORD_RE.findall(normalized)


_RUSSIAN_ENDINGS = (
    "ов",
    "ев",
    "ам",
    "ям",
    "ах",
    "ях",
    "ой",
    "ей",
    "ий",
    "ый",
    "ая",
    "яя",
    "ое",
    "ее",
    "ые",
    "ие",
    "ом",
    "ем",
    "а",
    "я",
    "ы",
    "и",
    "о",
    "е",
    "у",
    "ю",
    "ь",
    "й",
)

_ENGLISH_ENDINGS = ("ing", "es", "ed", "ly", "s")


def _resolve_ngram_n(n: int | None = None) -> int:
    if n is None:
        raw_n = os.environ.get("PLAGIARISM_NGRAM_N", "5")
        try:
            n = int(raw_n)
        except (TypeError, ValueError):
            n = 5
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 5
    return max(4, n)


def light_stem(token: str) -> str:
    """Лёгкий стеммер без внешних зависимостей."""
    token = token.lower().replace("ё", "е")
    if not token:
        return token
    if re.search(r"[а-я]", token):
        endings = _RUSSIAN_ENDINGS
    elif re.search(r"[a-z]", token):
        endings = _ENGLISH_ENDINGS
    else:
        return token

    changed = True
    while changed:
        changed = False
        for ending in endings:
            if token.endswith(ending) and len(token) - len(ending) >= 3:
                token = token[: -len(ending)]
                changed = True
                break
    return token


def _empty_known_data(n: int) -> dict:
    return {
        "exact": set(),
        "stemmed": set(),
        "sources": {},
        "stemmed_sources": {},
        "n": n,
    }


def load_known_ngrams(
    path: str | None = None, n: int | None = None
) -> dict:
    """Загружает демо-базу и строит точные и стеммированные n-граммы."""
    resolved_n = _resolve_ngram_n(n)
    file_path = (
        Path(path)
        if path is not None
        else Path(__file__).with_name("known_lyrics_demo.json")
    )
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_known_data(resolved_n)

    if not isinstance(data, list):
        return _empty_known_data(resolved_n)

    exact_ngrams: set[tuple[str, ...]] = set()
    stemmed_ngrams: set[tuple[str, ...]] = set()
    sources: dict[tuple[str, ...], str] = {}
    stemmed_sources: dict[tuple[str, ...], str] = {}

    for entry in data:
        source = None
        if isinstance(entry, str):
            fragment = entry
        elif isinstance(entry, dict):
            fragment = str(entry.get("text", "") or "")
            source_value = str(entry.get("source", "") or "").strip()
            source = source_value or None
        elif isinstance(entry, list):
            fragment = " ".join(str(part) for part in entry)
        else:
            continue

        tokens = normalize_tokens(fragment)
        if len(tokens) < resolved_n:
            continue
        for index in range(len(tokens) - resolved_n + 1):
            window = tuple(tokens[index : index + resolved_n])
            exact_ngrams.add(window)
            if source and window not in sources:
                sources[window] = source
            stemmed_window = tuple(light_stem(token) for token in window)
            stemmed_ngrams.add(stemmed_window)
            if source and stemmed_window not in stemmed_sources:
                stemmed_sources[stemmed_window] = source

    return {
        "exact": exact_ngrams,
        "stemmed": stemmed_ngrams,
        "sources": sources,
        "stemmed_sources": stemmed_sources,
        "n": resolved_n,
    }


def _prepare_known_data(known_data, n: int | None = None):
    if known_data is None:
        known_data = load_known_ngrams(n=n)

    if isinstance(known_data, dict):
        exact = set(known_data.get("exact", set()))
        stemmed = set(known_data.get("stemmed", set()))
        sources = known_data.get("sources") or {}
        stemmed_sources = known_data.get("stemmed_sources") or {}
        stored_n = known_data.get("n")
        resolved_n = _resolve_ngram_n(n if n is not None else stored_n)
        return exact, stemmed, sources, stemmed_sources, resolved_n

    return set(known_data), set(), {}, {}, _resolve_ngram_n(n)


def _plagiarism_matches(text: str, known_data, n: int | None = None) -> list[dict]:
    exact, stemmed, sources, stemmed_sources, resolved_n = _prepare_known_data(
        known_data, n
    )
    if not exact and not stemmed:
        return []

    tokens = normalize_tokens(text)
    if len(tokens) < resolved_n:
        return []

    matches: list[dict] = []
    seen_keys: set[tuple[str, ...]] = set()
    for index in range(len(tokens) - resolved_n + 1):
        window = tuple(tokens[index : index + resolved_n])
        key = tuple(light_stem(token) for token in window)

        if window in exact:
            source = sources.get(window)
        elif key in stemmed:
            source = stemmed_sources.get(key)
        else:
            continue

        if key in seen_keys:
            continue
        seen_keys.add(key)
        matches.append(
            {
                "key": key,
                "fragment": " ".join(window),
                "source": source,
                "n": resolved_n,
            }
        )
    return matches


def _format_plagiarism_reason(match: dict) -> str:
    n = match.get("n", 5)
    fragment = match.get("fragment", "")
    source = match.get("source")
    if source:
        return (
            f"найдено совпадение из {n} слов подряд "
            f"(источник: '{source}'): '{fragment}'"
        )
    return f"найдено совпадение из {n} слов подряд: '{fragment}'"


def find_plagiarism(
    text: str, known_data=None, n: int | None = None
) -> tuple[bool, str]:
    """Ищет точные и стеммированные совпадения n слов подряд."""
    matches = _plagiarism_matches(text, known_data, n)
    if not matches:
        return False, "ok"
    return True, _format_plagiarism_reason(matches[0])


def _normalize_for_phrase(text: str) -> str:
    normalized = text.lower().replace("ё", "е")
    return re.sub(r"\s+", " ", normalized).strip()


def find_cliches(text: str) -> list[str]:
    """Находит в тексте фразы-штампы из CLICHE_PHRASES."""
    normalized_text = _normalize_for_phrase(text)
    found: list[str] = []
    for phrase in CLICHE_PHRASES:
        if _normalize_for_phrase(phrase) in normalized_text and phrase not in found:
            found.append(phrase)
    return found


def _explicitly_requested_cliches(refine_request: str) -> set[str]:
    if not refine_request:
        return set()

    normalized_request = _normalize_for_phrase(refine_request)
    segments = re.split(r"[.!?\n;]+", normalized_request)
    keep_markers = re.compile(
        r"(остав|сохран|добав|верн|включ|пусть будет|не убирай)"
    )
    requested: set[str] = set()
    for phrase in CLICHE_PHRASES:
        normalized_phrase = _normalize_for_phrase(phrase)
        for segment in segments:
            if normalized_phrase in segment and keep_markers.search(segment):
                requested.add(phrase)
                break
    return requested


def find_internal_repeats(text: str) -> list[str]:
    """Ищет повторы строк и механические рифмы внутри текста."""
    reasons: list[str] = []
    raw_lines = text.splitlines()

    normalized_lines = [_normalize_for_phrase(line) for line in raw_lines]
    previous = None
    run_length = 0
    for line in normalized_lines:
        if not line:
            previous = None
            run_length = 0
            continue
        if line == previous:
            run_length += 1
        else:
            previous = line
            run_length = 1
        if run_length == 5:
            reasons.append(f"строка повторяется подряд 5 раз: «{line}»")

    stripped_text = text.strip()
    if not stripped_text:
        return reasons

    raw_blocks = [
        block
        for block in re.split(r"\n\s*\n", stripped_text)
        if block.strip()
    ]
    for block_index, block in enumerate(raw_blocks, start=1):
        block_lines = [line for line in block.splitlines() if line.strip()]
        last_words: list[str] = []
        seen_lines: set[str] = set()
        for line in block_lines:
            normalized_line = _normalize_for_phrase(line)
            if normalized_line in seen_lines:
                continue
            seen_lines.add(normalized_line)
            tokens = normalize_tokens(line)
            if tokens:
                last_words.append(tokens[-1])

        counts: dict[str, int] = {}
        for word in last_words:
            counts[word] = counts.get(word, 0) + 1
        for word, count in counts.items():
            if count > 1:
                reasons.append(
                    f"рифма «{word}» повторяется в блоке "
                    f"{block_index} {count} раза"
                )

    return reasons


def check_two_texts(
    text: str,
    brief: str,
    known_ngrams=None,
    n: int | None = None,
) -> tuple[bool, str]:
    """Проверяет ответ модели на соответствие правилам двух вариантов."""
    separators = _SEPARATOR_RE.findall(text)
    if len(separators) != 1:
        return False, "нужно ровно два варианта, разделённых строкой ---"

    parts = _SEPARATOR_RE.split(text)
    if len(parts) != 2:
        return False, "нужно ровно два варианта, разделённых строкой ---"

    first, second = parts[0].strip(), parts[1].strip()
    if len(first) < 80:
        return False, "первый вариант слишком короткий (меньше 80 символов)"
    if len(second) < 80:
        return False, "второй вариант слишком короткий (меньше 80 символов)"

    for pattern, label in _FORBIDDEN_MARKUP:
        if pattern.search(text):
            return False, f"запрещённая разметка для Suno: {label}"

    heading = _HEADING_RE.search(text)
    if heading:
        return False, f"запрещённые пояснения или заголовок: {heading.group(0).strip()}"

    for word in extract_forbidden(brief):
        if _contains_phrase(text, word):
            return False, f"использовано запрещённое слово: {word}"

    category_ok, category_reason = check_forbidden_categories(text, brief)
    if not category_ok:
        return False, category_reason

    cliches: list[str] = []
    for variant in (first, second):
        for phrase in find_cliches(variant):
            if phrase not in cliches:
                cliches.append(phrase)
    if cliches:
        return False, "убери штампы: " + ", ".join(cliches)

    repeat_reasons: list[str] = []
    for variant in (first, second):
        repeat_reasons.extend(find_internal_repeats(variant))
    if repeat_reasons:
        return False, "слишком много повторов рифм/строк: " + "; ".join(
            repeat_reasons
        )

    if known_ngrams is None:
        known_ngrams = load_known_ngrams(n=n)
    for variant in (first, second):
        hit, reason = find_plagiarism(variant, known_ngrams, n=n)
        if hit:
            return False, reason

    if _jaccard(first, second) > 0.7:
        return False, "варианты слишком похожи"

    return True, "ok"


def check_refine_output(
    new_text: str,
    brief: str,
    target: str,
    known_ngrams=None,
    n: int | None = None,
    old_texts: dict[int, str] | None = None,
    refine_request: str | None = None,
) -> tuple[bool, str]:
    """Проверяет ответ модели в режиме точечной правки."""
    text = new_text.strip()
    target = str(target)

    if target == "both":
        separators = _SEPARATOR_RE.findall(text)
        if len(separators) != 1:
            return False, "нужно ровно два текста, разделённых строкой ---"
        parts = _SEPARATOR_RE.split(text)
        if len(parts) != 2:
            return False, "нужно ровно два текста, разделённых строкой ---"
        first, second = parts[0].strip(), parts[1].strip()
        if len(first) < 80:
            return False, "первый вариант слишком короткий (меньше 80 символов)"
        if len(second) < 80:
            return False, "второй вариант слишком короткий (меньше 80 символов)"
    elif target in ("1", "2"):
        if _SEPARATOR_RE.search(text) or "---" in text:
            return False, "для правки одного варианта разделитель --- не нужен"
        if len(text) < 80:
            return False, "исправленный текст слишком короткий (меньше 80 символов)"
    else:
        return False, "неизвестная цель правки"

    if target == "both":
        variants_to_check = [first, second]
    else:
        variants_to_check = [text]

    for pattern, label in _FORBIDDEN_MARKUP:
        if pattern.search(text):
            return False, f"запрещённая разметка для Suno: {label}"

    heading = _HEADING_RE.search(text)
    if heading:
        return False, f"запрещённые пояснения или заголовок: {heading.group(0).strip()}"

    for word in extract_forbidden(brief):
        if _contains_phrase(text, word):
            return False, f"использовано запрещённое слово: {word}"

    category_ok, category_reason = check_forbidden_categories(text, brief)
    if not category_ok:
        return False, category_reason

    old_cliches: set[str] = set()
    if old_texts:
        for old_text in old_texts.values():
            old_cliches.update(find_cliches(old_text))
    requested_cliches = _explicitly_requested_cliches(refine_request or "")

    new_cliches: list[str] = []
    for variant in variants_to_check:
        for phrase in find_cliches(variant):
            if (
                phrase not in old_cliches
                and phrase not in requested_cliches
                and phrase not in new_cliches
            ):
                new_cliches.append(phrase)
    if new_cliches:
        return False, "убери штампы: " + ", ".join(new_cliches)

    repeat_reasons: list[str] = []
    for variant in variants_to_check:
        repeat_reasons.extend(find_internal_repeats(variant))
    if repeat_reasons:
        return False, "слишком много повторов рифм/строк: " + "; ".join(
            repeat_reasons
        )

    if known_ngrams is None:
        known_ngrams = load_known_ngrams(n=n)
    old_match_keys: set[tuple[str, ...]] = set()
    if old_texts:
        for old_text in old_texts.values():
            for match in _plagiarism_matches(old_text, known_ngrams, n=n):
                old_match_keys.add(match["key"])
    for variant in variants_to_check:
        for match in _plagiarism_matches(variant, known_ngrams, n=n):
            if match["key"] in old_match_keys:
                continue
            return False, _format_plagiarism_reason(match)

    return True, "ok"


_STRUCTURAL_REFINE_MARKERS = (
    "сократ",
    "расшир",
    "перепиши припев",
    "перепиши куплет",
    "усиль припев",
    "измени настроение",
    "сделай мрачнее",
    "сделай светлее",
    "сделай разговорнее",
    "сделай образнее",
    "убери пафос",
    "упрости рифмы",
)


def detect_refine_type(request: str) -> str:
    normalized = _normalize_for_phrase(request or "")
    if any(marker in normalized for marker in _STRUCTURAL_REFINE_MARKERS):
        return "structural"
    return "local"


def apply_chip(existing_text: str, chip_text: str) -> str:
    """Добавляет чип к запросу, не затирая ручной текст и без дублей."""
    existing = (existing_text or "").strip()
    chip = (chip_text or "").strip()
    if not existing:
        return chip
    if not chip:
        return existing

    normalized_existing = _normalize_for_phrase(existing)
    normalized_chip = _normalize_for_phrase(chip)
    if normalized_chip in normalized_existing:
        return existing

    existing = existing.rstrip(";\n\t ")
    if not existing:
        return chip
    return f"{existing}; {chip}"


def check_local_edit(
    old_text: str, new_text: str, request: str = ""
) -> tuple[bool, str]:
    """Проверяет, что точечная правка не меняет слишком много строк."""
    old_lines = [line.strip() for line in old_text.splitlines()]
    new_lines = [line.strip() for line in new_text.splitlines()]

    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    changed = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        changed += max(i2 - i1, j2 - j1)

    total = max(len(old_lines), len(new_lines))
    if total == 0:
        return True, "ok"
    threshold = 0.8 if detect_refine_type(request) == "structural" else 0.5
    if changed / total > threshold:
        return False, "слишком много изменений, правь только указанное"
    return True, "ok"


_REFINE_TARGET_LABELS = {
    "1": "первый вариант",
    "2": "второй вариант",
    "both": "оба варианта",
}


def build_refine_request(
    target: str, free_text: str, fields: dict | None = None
) -> str:
    """Собирает текст запроса на правку из свободного текста и полей."""
    target_key = str(target)
    label = _REFINE_TARGET_LABELS.get(target_key, target_key)
    lines = [f"Цель правки: {label}."]

    free = (free_text or "").strip()
    if free:
        lines.append(f"Запрос: {free}")

    if fields:
        for field in REFINE_FIELDS:
            value = str(fields.get(field, "") or "").strip()
            if not value or is_none_marker(value):
                continue
            if field == "Запреты":
                words = _parse_word_list(value)
                if words:
                    lines.append("Запреты: " + ", ".join(words))
            else:
                lines.append(f"{field}: {value}")

    return "\n".join(lines)
