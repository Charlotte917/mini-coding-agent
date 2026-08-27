import json
import time

from config import (
    CONTEXT_KEEP_RECENT_BLOCKS,
    CONTEXT_MANAGEMENT_ENABLED,
    CONTEXT_MAX_MESSAGES,
    CONTEXT_MAX_TOOL_OUTPUT_CHARS,
    MAX_COST_RMB,
    MAX_TOTAL_TOKENS,
)
from context_manager import ContextManager
from llm import LLM
from tools import TOOLS, execute_tool
from trajectory import TrajectoryLogger


class CodingAgent:
    def __init__(
        self,
        max_iterations=20,
        max_total_tokens=MAX_TOTAL_TOKENS,
        max_cost_rmb=MAX_COST_RMB,
    ):
        self.llm = LLM()
        self.max_iterations = max_iterations
        self.max_total_tokens = max_total_tokens
        self.max_cost_rmb = max_cost_rmb
        self.context_manager = ContextManager(
            enabled=CONTEXT_MANAGEMENT_ENABLED,
            max_messages=CONTEXT_MAX_MESSAGES,
            keep_recent_blocks=CONTEXT_KEEP_RECENT_BLOCKS,
            max_tool_output_chars=CONTEXT_MAX_TOOL_OUTPUT_CHARS,
        )
        self.llm_call_count = 0
        print("CodingAgent 初始化成功")

    def call_llm(self, messages, **kwargs):
        self.llm_call_count += 1
        prepared_messages = self.context_manager.prepare_messages(messages)
        return self.llm.chat(prepared_messages, **kwargs)

    def create_plan(self, task):
        plan_messages = [
            {
                "role": "system",
                "content": (
                    "你只负责为 Coding Agent 制定简短的执行计划，不要开始执行。"
                    "后续执行阶段的 Coding Agent 可以独立使用以下能力："
                    "list_files 查看 workspace 目录，"
                    "search_files 搜索代码，"
                    "read_file 读取 workspace 文件，"
                    "write_file 创建或修改文件，"
                    "execute_bash 运行 Python、pytest、git status 和 git diff。"
                    "因此制定计划时，必须假设 Agent 能自己读取 workspace 文件并运行代码。"
                    "禁止要求用户粘贴代码、提供文件内容或手动运行命令。"
                    "请根据用户任务直接输出 3 到 5 个编号步骤，不要输出询问、解释或额外对话。"
                    "如果任务涉及修改代码，计划应覆盖："
                    "定位或读取代码、运行确认问题、修改代码、重新运行验证。"
                    "如果用户还要求查看改动或生成修改报告，"
                    "最后一步应包含 git status、git diff 和最终总结。"
                ),
            },
            {
                "role": "user",
                "content": task,
            },
        ]

        response = self.call_llm(plan_messages)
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

        response = self.call_llm(reflection_messages)
        return response.content

    @staticmethod
    def print_stats(stats):
        try:
            print("\n运行统计：")
            print(f"LLM 调用：{stats['llm_calls']}")
            print(f"Agent 轮数：{stats['iterations']}")
            print(f"Tool Calls：{stats['tool_calls']}")
            print(f"Reflection：{stats['reflections']}")
            print(f"耗时：{stats['duration_seconds']:.1f} 秒")
            print("\nToken Usage：")
            print(f"输入 Token：{stats['input_tokens']}")
            print(f"输出 Token：{stats['output_tokens']}")
            print(f"总 Token：{stats['total_tokens']}")
            print("\nEstimated Cost：")
            print(f"输入成本：{stats['input_cost_rmb']:.6f} 元")
            print(f"输出成本：{stats['output_cost_rmb']:.6f} 元")
            print(f"总估算成本：{stats['estimated_cost_rmb']:.6f} 元")
        except (OSError, UnicodeError) as error:
            print(f"警告：运行统计输出失败：{error}")

    def build_stats(
        self,
        start_time,
        iterations,
        tool_calls,
        reflections,
        status,
    ):
        token_usage = self.llm.get_usage()
        context_stats = self.context_manager.get_stats()

        return {
            "llm_calls": self.llm_call_count,
            "iterations": iterations,
            "tool_calls": tool_calls,
            "reflections": reflections,
            **token_usage,
            "max_total_tokens": self.max_total_tokens,
            "max_cost_rmb": self.max_cost_rmb,
            **context_stats,
            "duration_seconds": round(time.perf_counter() - start_time, 3),
            "status": status,
        }

    def check_budget(self):
        usage = self.llm.get_usage()

        if (
            self.max_total_tokens is not None
            and usage["total_tokens"] >= self.max_total_tokens
        ):
            return "token_limit"

        if (
            self.max_cost_rmb is not None
            and usage["estimated_cost_rmb"] >= self.max_cost_rmb
        ):
            return "cost_limit"

        return None

    def finish_if_budget_exceeded(
        self,
        trajectory,
        runtime_start,
        total_iterations,
        tool_call_count,
        reflection_count,
    ):
        status = self.check_budget()
        if status is None:
            return False

        usage = self.llm.get_usage()
        if status == "token_limit":
            final_answer = (
                "已达到 Token 使用上限，任务已安全停止。\n\n"
                f"当前总 Token：{usage['total_tokens']}\n"
                f"Token 上限：{self.max_total_tokens}"
            )
        else:
            final_answer = (
                "已达到成本预算上限，任务已安全停止。\n\n"
                f"当前估算成本：{usage['estimated_cost_rmb']:.6f} 元\n"
                f"成本上限：{self.max_cost_rmb:.6f} 元"
            )

        print("\nAgent：")
        print(final_answer)
        stats = self.build_stats(
            runtime_start,
            total_iterations,
            tool_call_count,
            reflection_count,
            status,
        )
        trajectory.finish(final_answer, total_iterations, stats=stats)
        self.print_stats(stats)
        return True

    def run(self, task):
        trajectory = TrajectoryLogger(task)
        runtime_start = time.perf_counter()
        self.llm_call_count = 0
        self.llm.reset_usage()
        self.context_manager.reset_stats()
        total_iterations = 0
        tool_call_count = 0
        reflection_count = 0

        try:
            plan = self.create_plan(task)
            trajectory.set_plan(plan)
            print("\n执行计划：")
            print(plan)

            if self.finish_if_budget_exceeded(
                trajectory,
                runtime_start,
                total_iterations,
                tool_call_count,
                reflection_count,
            ):
                return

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

            for iteration in range(1, self.max_iterations + 1):
                total_iterations = iteration
                trajectory.start_iteration(iteration)
                response = self.call_llm(messages, tools=TOOLS)
                messages.append(response)

                if self.finish_if_budget_exceeded(
                    trajectory,
                    runtime_start,
                    total_iterations,
                    tool_call_count,
                    reflection_count,
                ):
                    return

                if not response.tool_calls:
                    final_answer = response.content or ""
                    print("\nAgent：")
                    print(final_answer)
                    stats = self.build_stats(
                        runtime_start,
                        total_iterations,
                        tool_call_count,
                        reflection_count,
                        "success",
                    )
                    trajectory.finish(final_answer, total_iterations, stats=stats)
                    self.print_stats(stats)
                    return

                failed_result = None

                for tool_call in response.tool_calls:
                    tool_call_count += 1
                    arguments = json.loads(tool_call.function.arguments)
                    tool_name = tool_call.function.name
                    result = execute_tool(tool_name, arguments)
                    trajectory.record_tool_call(
                        iteration,
                        tool_name,
                        arguments,
                        result,
                    )

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": result,
                        }
                    )

                    if tool_name == "execute_bash" and self.bash_failed(result):
                        failed_result = result

                if failed_result is not None:
                    reflection_count += 1
                    reflection = self.create_reflection(messages, failed_result)
                    trajectory.record_reflection(
                        iteration,
                        failed_result,
                        reflection,
                    )
                    print("\nReflection：")
                    print(reflection)
                    messages.append(
                        {
                            "role": "assistant",
                            "content": f"Reflection：\n{reflection}",
                        }
                    )

                    if self.finish_if_budget_exceeded(
                        trajectory,
                        runtime_start,
                        total_iterations,
                        tool_call_count,
                        reflection_count,
                    ):
                        return

            final_answer = "达到最大执行轮数"
            print("\nAgent：")
            print(final_answer)
            stats = self.build_stats(
                runtime_start,
                total_iterations,
                tool_call_count,
                reflection_count,
                "max_iterations",
            )
            trajectory.finish(final_answer, total_iterations, stats=stats)
            self.print_stats(stats)
        except Exception as exc:
            stats = self.build_stats(
                runtime_start,
                total_iterations,
                tool_call_count,
                reflection_count,
                "error",
            )
            trajectory.finish(
                "",
                total_iterations,
                stats=stats,
                error=str(exc),
            )
            self.print_stats(stats)
            raise
