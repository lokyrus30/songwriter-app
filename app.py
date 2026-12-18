import re
from datetime import datetime

import streamlit as st

from db import (
    create_session,
    get_history,
    init_db,
    rollback_last,
    save_edit,
    save_variant,
    update_session,
)
from exporter import (
    build_export_meta,
    build_json_export,
    build_markdown,
    build_txt,
    build_zip_bundle,
)
from prompts import SYSTEM_PROMPT_GENERATE, SYSTEM_PROMPT_REFINE
from providers import build_provider_chain, generate_with_fallback, get_secret
from validator import (
    FIELD_DISPLAY_NAMES,
    REFINE_FIELDS,
    STRUCTURED_FIELDS,
    apply_chip,
    build_brief,
    build_refine_request,
    check_local_edit,
    check_refine_output,
    check_two_texts,
    extract_forbidden,
    is_none_marker,
    normalize_field_key,
)

MAX_ATTEMPTS = 3
_SEPARATOR_RE = re.compile(r"(?m)^\s*---\s*$")

REFINE_TARGETS = {
    "Вариант 1": "1",
    "Вариант 2": "2",
    "Оба варианта": "both",
}

QUICK_REFINE_CHIPS = (
    "Убери пафос",
    "Сделай разговорнее",
    "Сделай образнее",
    "Усиль припев",
    "Сократи припев",
    "Перепиши припев",
    "Добавь деталь",
    "Сделай мрачнее",
    "Сделай светлее",
    "Убери упоминания сезона",
    "Убери штампы",
    "Упрости рифмы",
)


def _category_none_from_brief(brief: str) -> list[str]:
    result: list[str] = []
    for line in brief.splitlines():
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        name = name.strip()
        value = value.strip()
        key = normalize_field_key(name)
        if not key or key not in FIELD_DISPLAY_NAMES or key == "forbidden_words":
            continue
        if "(запрещено)" in value.lower() or is_none_marker(value):
            if key not in result:
                result.append(key)
    return result


def _dedupe(items: list[str]) -> list[str]:
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


def _merge_unique(existing: list[str], additions: list[str]) -> list[str]:
    return _dedupe(list(existing) + list(additions))


def _effective_brief(
    base_brief: str, forbidden: list[str], category_none: list[str]
) -> str:
    parts = []
    if base_brief.strip():
        parts.append(base_brief.strip())
    if forbidden:
        parts.append("Запрещённые слова: " + ", ".join(forbidden))
    for category in category_none:
        display = FIELD_DISPLAY_NAMES.get(category, category)
        parts.append(f"{display}: нет (запрещено)")
    return "\n".join(parts)


def _collect_new_restrictions(
    refine_request: str, fields: dict[str, str]
) -> tuple[list[str], list[str]]:
    new_forbidden: list[str] = []
    new_categories: list[str] = []

    bans_value = str(fields.get("Запреты", "") or "").strip()
    if bans_value and not is_none_marker(bans_value):
        new_forbidden.extend(
            extract_forbidden("Запрещённые слова: " + bans_value)
        )
        bans_lower = bans_value.lower().replace("ё", "е")
        if "сезон" in bans_lower or "погод" in bans_lower:
            new_categories.append("season_weather")

    new_forbidden.extend(extract_forbidden(refine_request))

    lowered = refine_request.lower().replace("ё", "е")
    if "сезон" in lowered and any(
        marker in lowered
        for marker in (
            "убери",
            "убрать",
            "удали",
            "удалить",
            "не упоминай",
            "без упоминаний",
        )
    ):
        new_categories.append("season_weather")

    return _dedupe(new_forbidden), _dedupe(new_categories)


def _refine_user_message(
    effective_brief: str,
    target: str,
    old_texts: dict[int, str],
    refine_request: str,
) -> str:
    target_labels = {
        "1": "первый вариант",
        "2": "второй вариант",
        "both": "оба варианта",
    }
    lines = [
        f"Цель правки: {target_labels.get(target, target)}.",
        "",
        "Бриф:",
        effective_brief,
        "",
    ]
    if 1 in old_texts:
        lines.extend(["Текст 1:", old_texts[1].strip(), ""])
    if 2 in old_texts:
        lines.extend(["Текст 2:", old_texts[2].strip(), ""])
    lines.extend(["Запрос на правку:", refine_request])
    return "\n".join(lines)


def _add_chip(chip_text: str) -> None:
    current = str(st.session_state.get("refine_request_text", "") or "")
    st.session_state["refine_request_text"] = apply_chip(
        current, chip_text
    )
    st.session_state["refine_auto"] = True


def _get_ui_keys() -> dict[str, str]:
    return {
        "deepseek": (
            str(st.session_state.get("api_key_input", "") or "").strip()
            or get_secret("DEEPSEEK_API_KEY")
            or ""
        ),
        "openrouter": (
            str(
                st.session_state.get("openrouter_api_key_input", "") or ""
            ).strip()
            or get_secret("OPENROUTER_API_KEY")
            or ""
        ),
        "gemini": (
            str(
                st.session_state.get("gemini_api_key_input", "") or ""
            ).strip()
            or get_secret("GEMINI_API_KEY")
            or ""
        ),
        "groq": (
            str(st.session_state.get("groq_api_key_input", "") or "").strip()
            or get_secret("GROQ_API_KEY")
            or ""
        ),
    }


st.set_page_config(page_title="Генератор текстов песен")
st.title("Генератор текстов песен")
st.sidebar.text_input(
    "DeepSeek API Key",
    type="password",
    key="api_key_input",
)
st.sidebar.text_input(
    "OpenRouter API Key (бесплатный fallback)",
    type="password",
    key="openrouter_api_key_input",
)
st.sidebar.text_input(
    "Gemini API Key (бесплатный fallback)",
    type="password",
    key="gemini_api_key_input",
)
st.sidebar.text_input(
    "Groq API Key (бесплатный fallback)",
    type="password",
    key="groq_api_key_input",
)
ui_keys = _get_ui_keys()
available_providers = [
    provider["display_name"]
    for provider in build_provider_chain(ui_keys)
]
if available_providers:
    st.sidebar.caption(
        "Доступные провайдеры: " + ", ".join(available_providers)
    )
else:
    st.sidebar.caption("Доступные провайдеры: нет")
st.caption(
    "Проверка на плагиат локальная (по демо-базе n-грамм), "
    "не является юридической гарантией отсутствия совпадений."
)
init_db()

if "ui_rev" not in st.session_state:
    st.session_state["ui_rev"] = 0
if "variants" not in st.session_state:
    st.session_state["variants"] = {}
if "active_version_ids" not in st.session_state:
    st.session_state["active_version_ids"] = {}
if "forbidden" not in st.session_state:
    st.session_state["forbidden"] = []
if "category_none" not in st.session_state:
    st.session_state["category_none"] = []

mode = st.radio("Способ ввода", ["Свободно", "По пунктам"])

if mode == "Свободно":
    free_text = st.text_area("Бриф", height=200)
    brief = build_brief(free_text)
else:
    fields = {}
    for field in STRUCTURED_FIELDS:
        fields[field] = st.text_input(field)
    brief = build_brief(fields)

has_variants = bool(st.session_state.get("variants"))
generate_label = "Перегенерировать" if has_variants else "Сгенерировать"

if st.button(generate_label, key="generate_button"):
    if not brief.strip():
        st.warning("Введите бриф.")
    else:
        if not build_provider_chain(ui_keys):
            st.error("Ключи API не заданы ни для одного провайдера")
        else:
            user_message = brief
            last_reason = ""
            result = None

            for attempt in range(1, MAX_ATTEMPTS + 1):
                try:
                    raw = generate_with_fallback(
                        SYSTEM_PROMPT_GENERATE,
                        user_message,
                        ui_keys=ui_keys,
                        temperature=0.8,
                    )
                except Exception as exc:
                    st.error(f"Ошибка при обращении к API: {exc}")
                    last_reason = ""
                    break

                ok, reason = check_two_texts(raw, brief)
                if ok:
                    result = raw
                    break

                last_reason = reason
                if attempt < MAX_ATTEMPTS:
                    user_message = (
                        f"{brief}\n\n"
                        f"Исправь ошибки: {reason}. "
                        "Если указан фрагмент совпадения, перепиши именно его. "
                        "Верни строго два текста с разделителем ---."
                    )

            if result is not None:
                parts = _SEPARATOR_RE.split(result.strip())
                if len(parts) == 2:
                    first = parts[0].strip()
                    second = parts[1].strip()
                    session_id = st.session_state.get("session_id")
                    if (
                        session_id is None
                        or st.session_state.get("session_brief") != brief
                    ):
                        initial_forbidden = extract_forbidden(brief)
                        initial_categories = _category_none_from_brief(brief)
                        session_id = create_session(
                            brief,
                            forbidden=initial_forbidden,
                            category_none=initial_categories,
                        )
                        st.session_state["session_id"] = session_id
                        st.session_state["session_brief"] = brief
                        st.session_state["forbidden"] = initial_forbidden
                        st.session_state["category_none"] = initial_categories
                        st.session_state["variants"] = {}
                        st.session_state["active_version_ids"] = {}

                    id1 = save_variant(session_id, 1, first)
                    id2 = save_variant(session_id, 2, second)
                    st.session_state["variants"] = {1: first, 2: second}
                    st.session_state["active_version_ids"] = {1: id1, 2: id2}
                    st.session_state["ui_rev"] += 1
                else:
                    st.error("Не удалось разделить ответ на два варианта.")
            elif last_reason:
                st.error(
                    f"Не удалось получить корректные тексты за {MAX_ATTEMPTS} попытки. "
                    f"Последняя причина: {last_reason}"
                )

session_id = st.session_state.get("session_id")
variants = st.session_state.get("variants", {})
history_for_export = (
    get_history(session_id) if session_id is not None else []
)
max_version = max(
    (item["version"] for item in history_for_export), default=0
)
export_meta = build_export_meta(
    brief=st.session_state.get("session_brief") or brief,
    provider="auto",
    version=f"v{max_version}" if max_version else "",
)
export_ts = datetime.now().strftime("%Y%m%d_%H%M")

for slot in (1, 2):
    text = variants.get(slot)
    if not text:
        continue

    st.text_area(
        f"Текст {slot}",
        value=text,
        height=300,
        key=f"variant_text_{slot}_{st.session_state['ui_rev']}",
        label_visibility="collapsed",
    )

    history = get_history(session_id, slot) if session_id is not None else []
    active_id = st.session_state["active_version_ids"].get(slot)
    active_index = next(
        (i for i, item in enumerate(history) if item["id"] == active_id),
        None,
    )
    if active_index is None and history:
        active_index = len(history) - 1
        st.session_state["active_version_ids"][slot] = history[-1]["id"]

    can_rollback = active_index is not None and active_index > 0
    if st.button(
        "Отменить последнее",
        key=f"rollback_{slot}",
        disabled=not can_rollback,
    ):
        if can_rollback:
            previous = history[active_index - 1]
            previous_text = previous["text"]
            if active_index == len(history) - 1:
                rolled = rollback_last(session_id, slot)
                if rolled is not None:
                    previous_text = rolled
            st.session_state["variants"][slot] = previous_text
            st.session_state["active_version_ids"][slot] = previous["id"]
            st.session_state["ui_rev"] += 1
            st.rerun()

    st.divider()

with st.expander("История версий"):
    if session_id is None:
        st.caption("История появится после первой генерации.")
    else:
        history_all = history_for_export
        if not history_all:
            st.caption("Версий пока нет.")
        else:
            for item in reversed(history_all):
                fragment = " ".join(item["text"].split())
                if len(fragment) > 80:
                    fragment = fragment[:80].rstrip() + "…"
                st.markdown(
                    f"**Текст {item['slot']} · версия {item['version']} · "
                    f"{item['created_at']}**"
                )
                st.caption(fragment)
                is_active = (
                    st.session_state["active_version_ids"].get(item["slot"])
                    == item["id"]
                )
                if st.button(
                    "Восстановить",
                    key=f"restore_{item['id']}",
                    disabled=is_active,
                ):
                    st.session_state["variants"][item["slot"]] = item["text"]
                    st.session_state["active_version_ids"][item["slot"]] = item["id"]
                    st.session_state["ui_rev"] += 1
                    st.rerun()
            st.download_button(
                "Скачать историю (.json)",
                data=build_json_export(
                    variants, meta=export_meta, history=history_all
                ),
                file_name=f"songwriter_history_{export_ts}.json",
                mime="application/json",
                key="download_history_json",
            )

with st.expander("Экспорт текстов", expanded=False):
    include_meta = st.checkbox(
        "Добавлять метаданные (бриф/дата) в TXT",
        value=False,
        key="export_include_meta",
    )
    have_v1 = bool(variants.get(1))
    have_v2 = bool(variants.get(2))
    have_any = have_v1 or have_v2
    if not have_any:
        st.caption(
            "Сначала сгенерируйте тексты — после этого экспорт станет доступен."
        )

    history_export = history_for_export or None

    st.download_button(
        "Скачать Вариант 1 (.txt)",
        data=build_txt(
            variants.get(1, ""),
            meta=export_meta,
            include_meta=include_meta,
        ),
        file_name=f"songwriter_{export_ts}_v1.txt",
        mime="text/plain",
        key="download_v1_txt",
        disabled=not have_v1,
    )
    st.download_button(
        "Скачать Вариант 2 (.txt)",
        data=build_txt(
            variants.get(2, ""),
            meta=export_meta,
            include_meta=include_meta,
        ),
        file_name=f"songwriter_{export_ts}_v2.txt",
        mime="text/plain",
        key="download_v2_txt",
        disabled=not have_v2,
    )
    st.download_button(
        "Скачать оба варианта (.md)",
        data=build_markdown(
            variants, meta=export_meta, include_meta=True
        ),
        file_name=f"songwriter_{export_ts}.md",
        mime="text/markdown",
        key="download_both_md",
        disabled=not have_any,
    )
    st.download_button(
        "Скачать оба + бриф (.json)",
        data=build_json_export(variants, meta=export_meta),
        file_name=f"songwriter_{export_ts}.json",
        mime="application/json",
        key="download_both_json",
        disabled=not have_any,
    )
    st.download_button(
        "Скачать всё архивом (.zip)",
        data=build_zip_bundle(
            variants, meta=export_meta, history=history_export
        ),
        file_name=f"songwriter_{export_ts}.zip",
        mime="application/zip",
        key="download_all_zip",
        disabled=not have_any,
    )

if variants:
    with st.expander("Уточнить"):
        target_label = st.radio(
            "Что править",
            list(REFINE_TARGETS.keys()),
            key="refine_target",
        )
        refine_free = st.text_area(
            "Запрос на правку", key="refine_request_text", height=100
        )

        chip_columns = st.columns(2)
        for index, chip in enumerate(QUICK_REFINE_CHIPS):
            with chip_columns[index % 2]:
                st.button(
                    chip,
                    key=f"chip_{index}",
                    on_click=_add_chip,
                    args=(chip,),
                )

        refine_fields = {}
        for field in REFINE_FIELDS:
            refine_fields[field] = st.text_input(
                field, key=f"refine_field_{field}"
            )

        apply_clicked = st.button("Применить правку", key="apply_refine")
        auto_apply = st.session_state.pop("refine_auto", False)

        if apply_clicked or auto_apply:
            target = REFINE_TARGETS[target_label]
            refine_request = build_refine_request(
                target, refine_free, refine_fields
            )
            has_request = bool(refine_free.strip()) or any(
                str(value).strip() for value in refine_fields.values()
            )
            if not has_request:
                st.warning("Опишите правку или выберите быстрый чип.")
            else:
                current_session_id = st.session_state.get("session_id")
                current_variants = st.session_state.get("variants", {})
                needed_slots = (
                    [1, 2] if target == "both" else [int(target)]
                )
                if current_session_id is None or any(
                    not current_variants.get(slot) for slot in needed_slots
                ):
                    st.warning(
                        "Для выбранного варианта нет текста. "
                        "Сначала сгенерируйте тексты."
                    )
                else:
                    old_texts = {
                        slot: current_variants[slot] for slot in needed_slots
                    }
                    base_brief = (
                        st.session_state.get("session_brief") or brief
                    )
                    current_forbidden = list(
                        st.session_state.get("forbidden", [])
                    )
                    current_categories = list(
                        st.session_state.get("category_none", [])
                    )
                    new_forbidden, new_categories = (
                        _collect_new_restrictions(
                            refine_request, refine_fields
                        )
                    )
                    pending_forbidden = _merge_unique(
                        current_forbidden, new_forbidden
                    )
                    pending_categories = _merge_unique(
                        current_categories, new_categories
                    )
                    effective_brief = _effective_brief(
                        base_brief, pending_forbidden, pending_categories
                    )
                    base_user_message = _refine_user_message(
                        effective_brief, target, old_texts, refine_request
                    )

                    if not build_provider_chain(ui_keys):
                        st.error("Ключи API не заданы ни для одного провайдера")
                    else:
                        user_message = base_user_message
                        result = None
                        last_reason = ""

                        for attempt in range(1, MAX_ATTEMPTS + 1):
                            try:
                                raw = generate_with_fallback(
                                    SYSTEM_PROMPT_REFINE,
                                    user_message,
                                    ui_keys=ui_keys,
                                    temperature=0.8,
                                )
                            except Exception as exc:
                                st.error(
                                    f"Ошибка при обращении к API: {exc}"
                                )
                                last_reason = ""
                                break

                            ok, reason = check_refine_output(
                                raw,
                                effective_brief,
                                target,
                                old_texts=old_texts,
                                refine_request=refine_request,
                            )
                            if ok and target in ("1", "2"):
                                local_ok, local_reason = check_local_edit(
                                    old_texts[int(target)],
                                    raw,
                                    request=refine_request,
                                )
                                if not local_ok:
                                    ok, reason = False, local_reason

                            if ok:
                                result = raw
                                break

                            last_reason = reason
                            if attempt < MAX_ATTEMPTS:
                                user_message = (
                                    f"{base_user_message}\n\n"
                                    f"Исправь ошибки: {reason}. "
                                    "Если указан фрагмент совпадения, "
                                    "перепиши именно его. "
                                    "Верни только исправленный текст "
                                    "в требуемом формате."
                                )

                        if result is not None:
                            if target == "both":
                                parts = _SEPARATOR_RE.split(result.strip())
                                new_texts = {
                                    1: parts[0].strip(),
                                    2: parts[1].strip(),
                                }
                            else:
                                new_texts = {
                                    int(target): result.strip()
                                }

                            for slot, text_value in new_texts.items():
                                version_id = save_variant(
                                    current_session_id, slot, text_value
                                )
                                st.session_state["variants"][
                                    slot
                                ] = text_value
                                st.session_state["active_version_ids"][
                                    slot
                                ] = version_id

                            save_edit(
                                current_session_id,
                                target,
                                refine_request,
                                "refine",
                            )

                            if new_forbidden or new_categories:
                                st.session_state["forbidden"] = (
                                    pending_forbidden
                                )
                                st.session_state["category_none"] = (
                                    pending_categories
                                )
                                update_session(
                                    current_session_id,
                                    forbidden=pending_forbidden,
                                    category_none=pending_categories,
                                )

                            st.session_state["ui_rev"] += 1
                            st.rerun()
                        elif last_reason:
                            st.error(
                                f"Не удалось применить правку за "
                                f"{MAX_ATTEMPTS} попытки. "
                                f"Последняя причина: {last_reason}"
                            )
