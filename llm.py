from openai import OpenAI

from config import (
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
    OPENAI_MODEL,
)
from pricing import calculate_estimated_cost


class LLM:
    def __init__(self):
        self.client = OpenAI(
            api_key=OPENAI_API_KEY,
            base_url=OPENAI_BASE_URL,
        )
        self.reset_usage()

    def reset_usage(self):
        self.input_tokens = 0
        self.output_tokens = 0
        self.total_tokens = 0
        self.input_cost_rmb = 0.0
        self.output_cost_rmb = 0.0
        self.estimated_cost_rmb = 0.0

    def get_usage(self):
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "input_cost_rmb": round(self.input_cost_rmb, 10),
            "output_cost_rmb": round(self.output_cost_rmb, 10),
            "estimated_cost_rmb": round(self.estimated_cost_rmb, 10),
        }

    @staticmethod
    def _usage_value(usage, *field_names):
        for field_name in field_names:
            if isinstance(usage, dict):
                value = usage.get(field_name)
            else:
                value = getattr(usage, field_name, None)

            if value is None:
                continue

            try:
                return int(value)
            except (TypeError, ValueError):
                continue

        return 0

    def _record_usage(self, usage):
        if usage is None:
            return

        input_tokens = self._usage_value(
            usage,
            "prompt_tokens",
            "input_tokens",
        )
        output_tokens = self._usage_value(
            usage,
            "completion_tokens",
            "output_tokens",
        )
        total_tokens = self._usage_value(usage, "total_tokens")

        if total_tokens == 0:
            total_tokens = input_tokens + output_tokens

        cost = calculate_estimated_cost(
            OPENAI_MODEL,
            input_tokens,
            output_tokens,
        )

        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.total_tokens += total_tokens
        self.input_cost_rmb += cost["input_cost_rmb"]
        self.output_cost_rmb += cost["output_cost_rmb"]
        self.estimated_cost_rmb += cost["estimated_cost_rmb"]

    def chat(self, messages, tools=None):
        request = {
            "model": OPENAI_MODEL,
            "messages": messages,
        }

        if tools:
            request["tools"] = tools

        response = self.client.chat.completions.create(**request)
        self._record_usage(getattr(response, "usage", None))

        return response.choices[0].message
