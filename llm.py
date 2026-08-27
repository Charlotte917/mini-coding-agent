from openai import OpenAI

from config import (
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
    OPENAI_MODEL,
)


class LLM:
    def __init__(self):
        self.client = OpenAI(
            api_key=OPENAI_API_KEY,
            base_url=OPENAI_BASE_URL,
        )

    def chat(self, messages, tools=None):
        request = {
            "model": OPENAI_MODEL,
            "messages": messages,
        }

        if tools:
            request["tools"] = tools

        response = self.client.chat.completions.create(**request)

        return response.choices[0].message
