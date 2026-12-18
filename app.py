import os
import re

import streamlit as st
from openai import OpenAI

from db import (
    create_session,
    get_history,
    init_db,
    rollback_last,
    save_variant,
)
from prompts import SYSTEM_PROMPT_GENERATE
from validator import (
    STRUCTURED_FIELDS,
    build_brief,
    check_two_texts,
    extract_forbidden,
    is_none_marker,
)

MAX_ATTEMPTS = 3
_SEPARATOR_RE = re.compile(r"(?m)^\s*---\s*$")


def _category_none_from_brief(brief: str) -> list[str]:
    result: list[str] = []
    for line in brief.splitlines():
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        name = name.strip()
        value = value.strip()
        if not name or name == "Запрещённые слова":
            continue
        if "(запрещено)" in value.lower() or is_none_marker(value):
            if name not in result:
                result.append(name)
    return result


st.set_page_config(page_title="Генератор текстов песен")
st.title("Генератор текстов песен")
init_db()

if "ui_rev" not in st.session_state:
    st.session_state["ui_rev"] = 0
if "variants" not in st.session_state:
    st.session_state["variants"] = {}
if "active_version_ids" not in st.session_state:
    st.session_state["active_version_ids"] = {}

mode = st.radio("Способ ввода", ["Свободно", "По пунктам"])

if mode == "Свободно":
    free_text = st.text_area("Бриф", height=200)
    brief = build_brief(free_text)
else:
    fields = {}
    for field in STRUCTURED_FIELDS:
        fields[field] = st.text_input(field)
    brief = build_brief(fields)

if st.button("Сгенерировать"):
    if not brief.strip():
        st.warning("Введите бриф.")
    else:
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            st.error(
                "Не задана переменная окружения DEEPSEEK_API_KEY. "
                "Установите ключ и перезапустите приложение."
            )
        else:
            model = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
            client = OpenAI(base_url="https://api.deepseek.com", api_key=api_key)
            user_message = brief
            last_reason = ""
            result = None

            for attempt in range(1, MAX_ATTEMPTS + 1):
                try:
                    response = client.chat.completions.create(
                        model=model,
                        messages=[
                            {"role": "system", "content": SYSTEM_PROMPT_GENERATE},
                            {"role": "user", "content": user_message},
                        ],
                        temperature=0.8,
                    )
                    raw = response.choices[0].message.content or ""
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
                        session_id = create_session(
                            brief,
                            forbidden=extract_forbidden(brief),
                            category_none=_category_none_from_brief(brief),
                        )
                        st.session_state["session_id"] = session_id
                        st.session_state["session_brief"] = brief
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
        history_all = get_history(session_id)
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
