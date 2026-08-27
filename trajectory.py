import json
import re
from datetime import datetime
from pathlib import Path


MAX_TEXT_LENGTH = 4000
SENSITIVE_KEYWORDS = ("api_key", "authorization", "token", "secret", "password")
TOKEN_USAGE_KEYS = {
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "max_total_tokens",
}


class TrajectoryLogger:
    def __init__(self, task, logs_dir=None):
        self.logs_dir = Path(logs_dir or Path(__file__).parent / "logs")
        self.data = {
            "task": self._sanitize(task),
            "plan": "",
            "start_time": self._now(),
            "end_time": None,
            "iterations": [],
            "reflections": [],
            "final_answer": "",
            "total_iterations": 0,
            "stats": {},
        }

    @staticmethod
    def _now():
        return datetime.now().astimezone().isoformat(timespec="seconds")

    @classmethod
    def _sanitize_text(cls, value):
        value = re.sub(
            r"(?i)(authorization\s*[:=]\s*(?:bearer\s+)?)[^\s,;]+",
            r"\1[REDACTED]",
            value,
        )
        value = re.sub(
            r"(?i)([A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD)\s*=\s*)[^\s]+",
            r"\1[REDACTED]",
            value,
        )
        value = re.sub(r"\bsk-[A-Za-z0-9_-]{12,}\b", "[REDACTED]", value)

        if len(value) > MAX_TEXT_LENGTH:
            omitted = len(value) - MAX_TEXT_LENGTH
            return f"{value[:MAX_TEXT_LENGTH]}\n...[已截断 {omitted} 个字符]"

        return value

    @classmethod
    def _sanitize(cls, value):
        if isinstance(value, dict):
            sanitized = {}
            for key, item in value.items():
                normalized_key = str(key).lower()
                if (
                    normalized_key not in TOKEN_USAGE_KEYS
                    and any(word in normalized_key for word in SENSITIVE_KEYWORDS)
                ):
                    sanitized[key] = "[REDACTED]"
                else:
                    sanitized[key] = cls._sanitize(item)
            return sanitized

        if isinstance(value, (list, tuple)):
            return [cls._sanitize(item) for item in value]

        if isinstance(value, str):
            return cls._sanitize_text(value)

        return value

    def set_plan(self, plan):
        self.data["plan"] = self._sanitize(plan)

    def start_iteration(self, iteration):
        self.data["iterations"].append(
            {
                "iteration": iteration,
                "tool_calls": [],
            }
        )

    def record_tool_call(self, iteration, name, arguments, result):
        for item in reversed(self.data["iterations"]):
            if item["iteration"] == iteration:
                item["tool_calls"].append(
                    {
                        "name": name,
                        "arguments": self._sanitize(arguments),
                        "result": self._sanitize(result),
                    }
                )
                return

    def record_reflection(self, iteration, failed_result, reflection):
        self.data["reflections"].append(
            {
                "iteration": iteration,
                "failed_result": self._sanitize(failed_result),
                "reflection": self._sanitize(reflection),
            }
        )

    def finish(self, final_answer, total_iterations, stats=None, error=None):
        self.data["final_answer"] = self._sanitize(final_answer)
        self.data["total_iterations"] = total_iterations
        self.data["end_time"] = self._now()
        self.data["stats"] = self._sanitize(stats or {})

        if error is not None:
            self.data["error"] = self._sanitize(error)

        return self.save()

    def save(self):
        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            log_path = self.logs_dir / f"run_{timestamp}.json"
            log_path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return log_path
        except (OSError, TypeError, ValueError) as exc:
            print(f"警告：Trajectory 日志保存失败：{exc}")
            return None
