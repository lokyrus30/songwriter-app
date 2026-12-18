import difflib
import json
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

_SEASON_STEMS = (
    "осен",
    "зим",
    "весн",
    "весен",
    "лет",
    "дожд",
    "снег",
    "снеж",
    "лист",
    "листопад",
    "мороз",
    "жар",
    "сезон",
)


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


def build_brief(fields) -> str:
    """Формирует единый бриф из свободного текста или полей по пунктам."""
    if fields is None:
        return ""
    if isinstance(fields, str):
        return fields

    lines = []
    for field in STRUCTURED_FIELDS:
        value = str(fields.get(field, "") or "").strip()
        if not value:
            continue

        if field == "Запрещённые слова":
            if is_none_marker(value):
                continue
            words = _parse_word_list(value)
            if words:
                lines.append("Запрещённые слова: " + ", ".join(words))
            continue

        if is_none_marker(value):
            lines.append(f"{field}: нет (запрещено)")
        else:
            lines.append(f"{field}: {value}")

    return "\n".join(lines)


def _category_marked_none(brief: str, field: str) -> bool:
    for line in brief.splitlines():
        match = re.match(
            rf"\s*{re.escape(field)}\s*:\s*(.*)$", line, re.IGNORECASE
        )
        if match:
            value = match.group(1).strip()
            if "(запрещено)" in value.lower() or is_none_marker(value):
                return True
    return False


def check_forbidden_categories(text: str, brief: str) -> tuple[bool, str]:
    """Проверяет запреты категорий, отмеченных как «нет»."""
    if _category_marked_none(brief, "Сезон/погода"):
        normalized = text.lower().replace("ё", "е")
        for word in _WORD_RE.findall(normalized):
            if any(word.startswith(stem) for stem in _SEASON_STEMS):
                return False, "нарушен запрет категории: сезон/погода"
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


def load_known_ngrams(
    path: str | None = None, n: int = 5
) -> set[tuple[str, ...]]:
    """Загружает демо-базу известных фрагментов и строит n-граммы."""
    if n < 1:
        return set()

    file_path = (
        Path(path)
        if path is not None
        else Path(__file__).with_name("known_lyrics_demo.json")
    )
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()

    if not isinstance(data, list):
        return set()

    ngrams: set[tuple[str, ...]] = set()
    for entry in data:
        if isinstance(entry, str):
            tokens = normalize_tokens(entry)
        elif isinstance(entry, list):
            tokens = normalize_tokens(" ".join(str(part) for part in entry))
        else:
            continue

        if len(tokens) < n:
            continue
        for index in range(len(tokens) - n + 1):
            ngrams.add(tuple(tokens[index : index + n]))

    return ngrams


def find_plagiarism(
    text: str, known_ngrams: set[tuple[str, ...]], n: int = 5
) -> tuple[bool, str]:
    """Ищет в тексте совпадения из n слов подряд с демо-базой."""
    if not known_ngrams or n < 1:
        return False, "ok"

    tokens = normalize_tokens(text)
    if len(tokens) < n:
        return False, "ok"

    for index in range(len(tokens) - n + 1):
        fragment = tuple(tokens[index : index + n])
        if fragment in known_ngrams:
            phrase = " ".join(fragment)
            return True, f"найдено совпадение из {n} слов подряд: '{phrase}'"

    return False, "ok"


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
    known_ngrams: set[tuple[str, ...]] | None = None,
    n: int = 5,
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
    known_ngrams: set[tuple[str, ...]] | None = None,
    n: int = 5,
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
    for variant in variants_to_check:
        hit, reason = find_plagiarism(variant, known_ngrams, n=n)
        if hit:
            return False, reason

    return True, "ok"


def check_local_edit(old_text: str, new_text: str) -> tuple[bool, str]:
    """Проверяет, что точечная правка изменила не более половины строк."""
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
    if changed / total > 0.5:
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
