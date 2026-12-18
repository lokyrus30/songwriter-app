import os

import streamlit as st
from openai import OpenAI

from prompts import SYSTEM_PROMPT_GENERATE
from validator import STRUCTURED_FIELDS, build_brief, check_two_texts

MAX_ATTEMPTS = 3

st.set_page_config(page_title="Генератор текстов песен")
st.title("Генератор текстов песен")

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
                st.text_area("Ответ модели", result, height=400)
            elif last_reason:
                st.error(
                    f"Не удалось получить корректные тексты за {MAX_ATTEMPTS} попытки. "
                    f"Последняя причина: {last_reason}"
                )
