import os

import streamlit as st
from openai import OpenAI

from prompts import SYSTEM_PROMPT_GENERATE

st.set_page_config(page_title="Генератор текстов песен")
st.title("Генератор текстов песен")

brief = st.text_area("Бриф", height=200)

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
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT_GENERATE},
                        {"role": "user", "content": brief},
                    ],
                    temperature=0.8,
                )
                content = response.choices[0].message.content
            except Exception as exc:
                st.error(f"Ошибка при обращении к API: {exc}")
            else:
                if not content or not content.strip():
                    st.error("API вернул пустой ответ.")
                else:
                    st.text_area("Ответ модели", content, height=400)
