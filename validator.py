import re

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
    r"(?mi)^\s*(?:вариант\s*[12]|вот\s+текст|изменено|куплет(?:\s+\d+)?|припев)\s*[:.\-—]?\s*$"
)

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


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


def check_two_texts(text: str, brief: str) -> tuple[bool, str]:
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

    if _jaccard(first, second) > 0.7:
        return False, "варианты слишком похожи"

    return True, "ok"
