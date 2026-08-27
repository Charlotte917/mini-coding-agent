import shlex
import sys
from pathlib import Path

from environment import LocalEnvironment


WORKSPACE_DIR = (Path(__file__).resolve().parent / "workspace").resolve()
COMMAND_TIMEOUT = 30
EXECUTION_ENVIRONMENT = LocalEnvironment()
MAX_SEARCH_RESULTS = 50
MAX_SEARCH_LINE_LENGTH = 300
SEARCHABLE_EXTENSIONS = {
    ".c", ".cpp", ".css", ".go", ".h", ".hpp", ".html", ".ini",
    ".java", ".js", ".json", ".jsx", ".kt", ".md", ".php", ".ps1",
    ".py", ".rb", ".rs", ".scss", ".sh", ".sql", ".swift", ".toml",
    ".ts", ".tsx", ".txt", ".xml", ".yaml", ".yml",
}
SEARCHABLE_FILENAMES = {"Dockerfile", "LICENSE", "Makefile", "README"}
SKIPPED_DIRECTORIES = {".git", ".idea", ".venv", "__pycache__", "node_modules", "venv"}


def list_files(path="."):
    target = (WORKSPACE_DIR / path).resolve()

    if target != WORKSPACE_DIR and WORKSPACE_DIR not in target.parents:
        return "错误：只能查看 workspace 目录内的文件。"

    if not target.exists():
        return f"错误：路径不存在：{path}"

    if not target.is_dir():
        return f"错误：该路径不是目录：{path}"

    items = sorted(target.iterdir(), key=lambda item: (item.is_file(), item.name.lower()))

    if not items:
        return "目录为空。"

    return "\n".join(
        f"[{'DIR' if item.is_dir() else 'FILE'}] {item.name}"
        for item in items
    )


def read_file(path):
    target = (WORKSPACE_DIR / path).resolve()

    if target != WORKSPACE_DIR and WORKSPACE_DIR not in target.parents:
        return "错误：只能读取 workspace 目录内的文件。"

    if not target.exists():
        return f"错误：路径不存在：{path}"

    if not target.is_file():
        return f"错误：该路径不是文件：{path}"

    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"错误：无法以 UTF-8 文本格式读取文件：{path}"


def search_files(keyword, path="."):
    if not keyword.strip():
        return "错误：搜索关键词不能为空。"

    target = (WORKSPACE_DIR / path).resolve()

    if target != WORKSPACE_DIR and WORKSPACE_DIR not in target.parents:
        return "错误：只能搜索 workspace 目录内的文件。"

    if not target.exists():
        return f"错误：路径不存在：{path}"

    if not target.is_dir():
        return f"错误：该路径不是目录：{path}"

    results = []
    normalized_keyword = keyword.casefold()

    for file_path in sorted(target.rglob("*")):
        relative_path = file_path.relative_to(WORKSPACE_DIR)

        if any(part in SKIPPED_DIRECTORIES for part in relative_path.parts):
            continue

        resolved_file = file_path.resolve()
        if resolved_file != WORKSPACE_DIR and WORKSPACE_DIR not in resolved_file.parents:
            continue

        if not file_path.is_file():
            continue

        if file_path.suffix.lower() not in SEARCHABLE_EXTENSIONS and file_path.name not in SEARCHABLE_FILENAMES:
            continue

        try:
            lines = file_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue

        for line_number, line in enumerate(lines, start=1):
            if normalized_keyword not in line.casefold():
                continue

            if len(results) >= MAX_SEARCH_RESULTS:
                return "\n".join(results) + f"\n结果已截断，最多返回 {MAX_SEARCH_RESULTS} 条匹配。"

            preview = line.strip()
            if len(preview) > MAX_SEARCH_LINE_LENGTH:
                preview = preview[:MAX_SEARCH_LINE_LENGTH] + "..."

            results.append(f"{relative_path.as_posix()}:{line_number}: {preview}")

    if not results:
        return f"未找到关键词：{keyword}"

    return "\n".join(results)


def write_file(path, content):
    target = (WORKSPACE_DIR / path).resolve()

    if target != WORKSPACE_DIR and WORKSPACE_DIR not in target.parents:
        return "错误：只能写入 workspace 目录内的文件。"

    if target.exists() and not target.is_file():
        return f"错误：该路径不是文件：{path}"

    if not target.parent.exists():
        return f"错误：父目录不存在：{target.parent.relative_to(WORKSPACE_DIR)}"

    if not target.parent.is_dir():
        return f"错误：父路径不是目录：{target.parent.relative_to(WORKSPACE_DIR)}"

    try:
        target.write_text(content, encoding="utf-8")
    except OSError as error:
        return f"错误：写入文件失败：{error}"

    return f"已写入 {path}"


def execute_bash(command):
    if any(symbol in command for symbol in ("&", "|", ">", "<", ";")):
        return "错误：不支持管道、重定向或多命令拼接。"

    try:
        parts = shlex.split(command)
    except ValueError as error:
        return f"错误：命令格式无效：{error}"

    if not parts:
        return "错误：命令不能为空。"

    program = Path(parts[0]).name.lower()
    arguments = parts[1:]

    if program in {"python", "python.exe"}:
        if arguments[:2] == ["-m", "pytest"]:
            safe_command = [sys.executable, *arguments]
        elif arguments and arguments[0].endswith(".py"):
            script = (WORKSPACE_DIR / arguments[0]).resolve()
            if script != WORKSPACE_DIR and WORKSPACE_DIR not in script.parents:
                return "错误：只能运行 workspace 目录内的 Python 脚本。"
            if not script.is_file():
                return f"错误：Python 脚本不存在：{arguments[0]}"
            safe_command = [sys.executable, str(script), *arguments[1:]]
        else:
            return "错误：Python 只允许运行 workspace 中的 .py 脚本或 -m pytest。"
    elif program in {"pytest", "pytest.exe"}:
        safe_command = [sys.executable, "-m", "pytest", *arguments]
    elif program in {"git", "git.exe"} and arguments and arguments[0] in {"status", "diff"}:
        safe_command = parts
    else:
        return "错误：当前只允许 python、pytest、git status 和 git diff。"

    result = EXECUTION_ENVIRONMENT.run(
        safe_command,
        cwd=WORKSPACE_DIR,
        timeout=COMMAND_TIMEOUT,
    )

    output = (
        f"exit_code: {result.exit_code}\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )

    if result.error:
        output += f"\nerror: {result.error}"

    return output


LIST_FILES_TOOL = {
    "type": "function",
    "function": {
        "name": "list_files",
        "description": "查看 workspace 目录或其子目录中的文件。",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "相对于 workspace 的目录路径；查看根目录时使用 .",
                }
            },
        },
    },
}


READ_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "读取 workspace 目录或其子目录中的 UTF-8 文本文件。",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "相对于 workspace 的文件路径，例如 multiplication_table.py。",
                }
            },
            "required": ["path"],
        },
    },
}


SEARCH_FILES_TOOL = {
    "type": "function",
    "function": {
        "name": "search_files",
        "description": "在 workspace 目录中递归搜索文本或代码，返回匹配文件、行号和内容。",
        "parameters": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "要搜索的关键词，例如 add 或 login。",
                },
                "path": {
                    "type": "string",
                    "description": "相对于 workspace 的目录路径；搜索整个 workspace 时使用 .",
                },
            },
            "required": ["keyword"],
        },
    },
}


WRITE_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "使用 UTF-8 在 workspace 目录或其已存在的子目录中写入文本文件。",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "相对于 workspace 的文件路径，例如 bug_demo.py。",
                },
                "content": {
                    "type": "string",
                    "description": "要写入文件的完整文本内容。",
                },
            },
            "required": ["path", "content"],
        },
    },
}


EXECUTE_BASH_TOOL = {
    "type": "function",
    "function": {
        "name": "execute_bash",
        "description": (
            "在 workspace 目录中执行受限命令，并返回 stdout、stderr 和退出状态。"
            "支持 Python 脚本、pytest、git status 和 git diff。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "要执行的命令，例如 python multiplication_table.py。",
                }
            },
            "required": ["command"],
        },
    },
}


TOOLS = [
    LIST_FILES_TOOL,
    SEARCH_FILES_TOOL,
    READ_FILE_TOOL,
    WRITE_FILE_TOOL,
    EXECUTE_BASH_TOOL,
]


TOOL_REGISTRY = {
    "list_files": list_files,
    "search_files": search_files,
    "read_file": read_file,
    "write_file": write_file,
    "execute_bash": execute_bash,
}


def execute_tool(name, arguments):
    tool = TOOL_REGISTRY.get(name)

    if tool is None:
        return f"错误：未知工具 {name}"

    return tool(**arguments)
