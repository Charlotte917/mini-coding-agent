import copy


class ContextManager:
    def __init__(
        self,
        enabled=True,
        max_messages=30,
        keep_recent_blocks=8,
        max_tool_output_chars=4000,
    ):
        self.enabled = enabled
        self.max_messages = max_messages
        self.keep_recent_blocks = keep_recent_blocks
        self.max_tool_output_chars = max_tool_output_chars
        self.reset_stats()

    def reset_stats(self):
        self.context_trim_events = 0
        self.truncated_tool_outputs = 0

    def get_stats(self):
        return {
            "context_trim_events": self.context_trim_events,
            "truncated_tool_outputs": self.truncated_tool_outputs,
        }

    @staticmethod
    def _value(message, name, default=None):
        if isinstance(message, dict):
            return message.get(name, default)
        return getattr(message, name, default)

    @classmethod
    def _role(cls, message):
        return cls._value(message, "role", "")

    @classmethod
    def _has_tool_calls(cls, message):
        return bool(cls._value(message, "tool_calls", None))

    @classmethod
    def _pinned_count(cls, messages):
        index = 0

        if index < len(messages) and cls._role(messages[index]) == "system":
            index += 1

        if index < len(messages) and cls._role(messages[index]) == "user":
            index += 1

        if index < len(messages) and cls._role(messages[index]) == "assistant":
            content = cls._value(messages[index], "content", "") or ""
            if content.startswith("执行计划："):
                index += 1

        return index

    @classmethod
    def _build_blocks(cls, messages):
        blocks = []
        index = 0

        while index < len(messages):
            message = messages[index]
            role = cls._role(message)

            if role == "assistant" and cls._has_tool_calls(message):
                block = [message]
                index += 1
                while index < len(messages) and cls._role(messages[index]) == "tool":
                    block.append(messages[index])
                    index += 1
                blocks.append(block)
                continue

            if role == "tool":
                index += 1
                continue

            blocks.append([message])
            index += 1

        return blocks

    def _truncate_tool_content(self, content):
        if not isinstance(content, str):
            return content, False

        if len(content) <= self.max_tool_output_chars:
            return content, False

        marker = "\n[中间内容因上下文管理被截断]\n"
        available = max(self.max_tool_output_chars - len(marker), 2)
        head_length = available // 2
        tail_length = available - head_length
        omitted = len(content) - head_length - tail_length
        marker = f"\n[中间内容因上下文管理被截断，共省略 {omitted} 字符]\n"
        available = max(self.max_tool_output_chars - len(marker), 2)
        head_length = available // 2
        tail_length = available - head_length
        omitted = len(content) - head_length - tail_length
        marker = f"\n[中间内容因上下文管理被截断，共省略 {omitted} 字符]\n"

        return (
            content[:head_length] + marker + content[-tail_length:],
            True,
        )

    def _truncate_tool_messages(self, messages):
        truncated_count = 0

        for message in messages:
            if self._role(message) != "tool":
                continue

            content = self._value(message, "content", "")
            truncated, changed = self._truncate_tool_content(content)
            if not changed:
                continue

            if isinstance(message, dict):
                message["content"] = truncated
            else:
                message.content = truncated
            truncated_count += 1

        return truncated_count

    def prepare_messages(self, messages):
        prepared = copy.deepcopy(messages)

        if not self.enabled:
            return prepared

        truncated_count = self._truncate_tool_messages(prepared)
        pinned_count = self._pinned_count(prepared)
        pinned = prepared[:pinned_count]
        blocks = self._build_blocks(prepared[pinned_count:])
        original_block_count = len(blocks)

        if len(blocks) > self.keep_recent_blocks:
            blocks = blocks[-self.keep_recent_blocks:]

        while (
            len(pinned) + sum(len(block) for block in blocks)
            > self.max_messages
            and len(blocks) > 1
        ):
            blocks.pop(0)

        trimmed_blocks = len(blocks) < original_block_count
        if truncated_count or trimmed_blocks:
            self.context_trim_events += 1
            self.truncated_tool_outputs += truncated_count

        return pinned + [message for block in blocks for message in block]
