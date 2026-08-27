import subprocess
from dataclasses import dataclass


@dataclass
class ExecutionResult:
    exit_code: int
    stdout: str
    stderr: str
    error: str = ""


class LocalEnvironment:
    def run(self, args, cwd, timeout):
        try:
            result = subprocess.run(
                args,
                cwd=cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            return ExecutionResult(
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        except subprocess.TimeoutExpired as error:
            return ExecutionResult(
                exit_code=-1,
                stdout=error.stdout or "",
                stderr=error.stderr or "",
                error=f"命令执行超过 {timeout} 秒，已停止。",
            )
        except OSError as error:
            return ExecutionResult(
                exit_code=-1,
                stdout="",
                stderr=str(error),
            )
