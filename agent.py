import json

from llm import LLM
from tools import TOOLS, execute_bash, list_files, read_file, search_files, write_file


class CodingAgent:
    def __init__(self, max_iterations=10):
        self.llm = LLM()
        self.max_iterations = max_iterations
        print("CodingAgent 初始化成功")

    def create_plan(self, task):
        plan_messages = [
            {
                "role": "system",
                "content": (
                    "你负责为 Coding Agent 制定简短的执行计划。"
                    "请根据用户任务输出 3 到 5 个步骤，只输出计划，不要开始执行。"
                    "计划应简洁、具体，并包含必要的定位、验证和重新测试步骤。"
                    "如果任务涉及修改代码，最后一步应包含查看代码改动并整理修改报告。"
                ),
            },
            {
                "role": "user",
                "content": task,
            },
        ]

        response = self.llm.chat(plan_messages)
        return response.content

    @staticmethod
    def bash_failed(result):
        if result.startswith("错误："):
            return True

        for line in result.splitlines():
            if line.startswith("exit_code:"):
                try:
                    return int(line.split(":", 1)[1].strip()) != 0
                except ValueError:
                    return True

        return False

    def create_reflection(self, messages, failed_result):
        reflection_messages = [
            *messages,
            {
                "role": "user",
                "content": (
                    "刚才的 execute_bash 执行失败了。"
                    "请根据当前任务、执行计划、已执行操作和最新错误，"
                    "简短分析失败原因以及下一步应该如何调整。"
                    "只做分析，不要调用工具，控制在 2 到 4 句。\n\n"
                    f"最新失败结果：\n{failed_result}"
                ),
            },
        ]

        response = self.llm.chat(reflection_messages)
        return response.content

    def run(self, task):
        plan = self.create_plan(task)
        print("\n执行计划：")
        print(plan)

        messages = [
            {
                "role": "system",
                "content": (
                    "你是一个 Coding Agent，负责帮助用户分析和解决代码问题。"
                    "当用户要求查看 workspace 中的文件时，请调用 list_files 工具。"
                    "当不知道相关代码在哪个文件时，请调用 search_files 工具搜索定位。"
                    "当用户要求查看或分析某个文件时，请调用 read_file 工具读取真实内容，不要猜测。"
                    "当用户要求运行程序或测试时，请调用 execute_bash 工具真实执行命令。"
                    "当需要创建或修改文件时，请调用 write_file 工具写入完整文件内容。"
                    "你已经在当前消息中制定了执行计划，请参考计划行动。"
                    "如果工具结果表明计划需要调整，可以灵活改变后续步骤。"
                    "如果本次任务使用 write_file 修改了代码，在准备结束前先调用 execute_bash 执行 git status。"
                    "如果 workspace 是 Git 仓库，再执行 git diff 查看实际改动；"
                    "不得执行 git add、git commit 或 git push。"
                    "如果 git status 表明 workspace 不是 Git 仓库，不要重试 Git 命令，"
                    "应根据 write_file 的调用记录和最后一次测试结果完成总结。"
                    "最终修改报告必须清晰包含：修改文件、主要修改、修改原因、"
                    "验证命令和验证结果。"
                    "如果未修改任何文件，则无需执行 Git 命令，但仍要说明检查和验证结果。"
                ),
            },
            {
                "role": "user",
                "content": task,
            },
            {
                "role": "assistant",
                "content": f"执行计划：\n{plan}",
            },
        ]

        for _ in range(self.max_iterations):
            response = self.llm.chat(messages, tools=TOOLS)
            messages.append(response)

            if not response.tool_calls:
                print("\nAgent：")
                print(response.content)
                return

            failed_result = None

            for tool_call in response.tool_calls:
                arguments = json.loads(tool_call.function.arguments)

                if tool_call.function.name == "list_files":
                    result = list_files(**arguments)
                elif tool_call.function.name == "search_files":
                    result = search_files(**arguments)
                elif tool_call.function.name == "read_file":
                    result = read_file(**arguments)
                elif tool_call.function.name == "execute_bash":
                    result = execute_bash(**arguments)
                elif tool_call.function.name == "write_file":
                    result = write_file(**arguments)
                else:
                    result = f"错误：未知工具 {tool_call.function.name}"

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result,
                    }
                )

                if tool_call.function.name == "execute_bash" and self.bash_failed(result):
                    failed_result = result

            if failed_result is not None:
                reflection = self.create_reflection(messages, failed_result)
                print("\nReflection：")
                print(reflection)
                messages.append(
                    {
                        "role": "assistant",
                        "content": f"Reflection：\n{reflection}",
                    }
                )

        print("\nAgent：")
        print("达到最大执行轮数")
