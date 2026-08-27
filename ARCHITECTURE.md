# Mini Coding Agent 项目架构

本页展示 Mini Coding Agent 当前已经实现的系统结构。主图强调 Agent 控制流、模型调用、工具执行、安全边界、资源治理与可观测性之间的关系。

## 总体架构图

```mermaid
flowchart TB
    subgraph Entry["1. 用户与入口层"]
        USER["用户代码任务"]
        MAIN["main.py<br/>读取任务并创建 CodingAgent"]
        USER --> MAIN
    end

    subgraph Core["2. Agent 编排层 · agent.py"]
        AGENT["CodingAgent<br/>任务总控制器"]
        PLAN["Planning<br/>生成执行计划"]
        LOOP["Agent Loop<br/>解析响应并决定下一步"]
        REFLECT["Reflection<br/>仅在 execute_bash 失败后触发"]
        FULL["Full Messages<br/>完整任务状态与执行历史"]
        BUDGET["Resource / Budget Control<br/>max_iterations · max_total_tokens · max_cost_rmb"]
        STOP["Safe Stop<br/>max_iterations / token_limit / cost_limit"]
        FINAL["最终回答 / 修改报告"]

        AGENT --> PLAN
        PLAN --> FULL
        AGENT --> LOOP
        LOOP --> FULL
        REFLECT --> FULL
        BUDGET -->|"未达到限制"| AGENT
        BUDGET -->|"达到限制"| STOP
        AGENT -->|"任务完成"| FINAL
    end

    MAIN --> AGENT

    subgraph Model["3. 模型、上下文与计量层"]
        CONTEXT["ContextManager<br/>固定上下文 · 最近 blocks<br/>工具输出首尾截断 · 工具块完整性"]
        PREPARED["Prepared Messages<br/>仅供本次模型调用"]
        LLM["llm.py<br/>OpenAI-compatible API<br/>累计 Token Usage / Estimated Cost"]
        PRICING["pricing.py<br/>模型价格配置与逐请求成本计算"]

        CONTEXT --> PREPARED
        PREPARED --> LLM
        PRICING -->|"价格阶梯"| LLM
    end

    FULL -->|"call_llm(messages)"| CONTEXT
    LLM -->|"响应返回，usage 已累计"| BUDGET

    subgraph ToolLayer["4. Tool Calling 与工作区工具层 · tools.py"]
        SCHEMAS["TOOLS<br/>提供给 LLM 的 Tool Schemas"]
        DISPATCH["execute_tool<br/>统一工具调度"]
        REGISTRY["TOOL_REGISTRY<br/>工具名称到 Python 函数的映射"]
        FILETOOLS["文件类工具<br/>list_files · search_files<br/>read_file · write_file"]
        BASH["execute_bash"]
        POLICY["Safety Policy<br/>命令白名单 · 路径保护 · 参数解析<br/>no shell=True · 30 秒 timeout"]
        WORKSPACE["workspace/<br/>允许访问的文件边界"]
        RESULT["Tool Result / Observation"]

        DISPATCH --> REGISTRY
        REGISTRY --> FILETOOLS
        REGISTRY --> BASH
        FILETOOLS --> WORKSPACE
        FILETOOLS --> RESULT
        BASH --> POLICY
    end

    SCHEMAS -.->|"仅在 Agent Loop 调用时提供 Tool Schemas"| LLM
    AGENT -->|"tool_calls"| DISPATCH

    subgraph Execution["5. 本地执行环境层 · environment.py"]
        LOCAL["LocalEnvironment<br/>执行已通过安全检查的参数列表"]
        PROCESS["subprocess.run"]
        HOST["Host Operating System<br/>宿主机操作系统"]

        LOCAL --> PROCESS
        PROCESS --> HOST
    end

    POLICY --> LOCAL
    WORKSPACE -.->|"cwd 与脚本路径边界"| LOCAL
    LOCAL --> RESULT
    RESULT -->|"成功或普通观察"| FULL
    RESULT -->|"execute_bash 非零退出状态"| REFLECT

    subgraph Observe["6. 可观测性旁路"]
        TRAJECTORY["TrajectoryLogger<br/>任务 · Plan · Tool · Reflection · Final"]
        STATS["Runtime Statistics<br/>调用次数 · Token · Cost · Context Stats · Status"]
        LOGS["logs/run_*.json"]

        STATS --> TRAJECTORY
        TRAJECTORY --> LOGS
    end

    AGENT -.->|"完整执行过程"| TRAJECTORY
    AGENT -.->|"轮次、工具调用与结束状态"| STATS
    LLM -.->|"Token Usage 与 Estimated Cost"| STATS
    CONTEXT -.->|"Context Trim Statistics"| STATS

    CONFIG["config.py<br/>模型、预算与上下文配置"]
    CONFIG -.-> AGENT
    CONFIG -.-> LLM
    CONFIG -.-> CONTEXT
```

## 核心控制流

用户任务从 `main.py` 进入，由 `CodingAgent` 统一控制 Planning、Agent Loop、Reflection、预算检查和最终回答。`CodingAgent` 维护完整消息历史，并通过统一的 `call_llm()` 入口调用模型。

Planning 本身也是一次 LLM 调用，并通过统一的 `call_llm()` 入口经过 `ContextManager` 后进入模型层。

模型返回普通 `content` 时，Agent 可以结束任务并生成最终报告；返回 `tool_calls` 时，Agent 会通过 Tool Registry 执行对应工具，再把观察结果加入下一轮上下文。

## 工具执行

`TOOLS` 是发送给模型的工具说明，`TOOL_REGISTRY` 是 Python 运行时的函数映射，两者属于同一套工具系统的不同部分。

Planning 和 Reflection 的模型调用不携带 Tools；只有 Agent Loop 调用模型时才会提供 `TOOLS` 中的 Tool Schemas。

文件类工具直接在 `workspace/` 安全边界内操作。`execute_bash` 先完成命令白名单、路径和参数检查，再把合法参数交给 `LocalEnvironment`。`LocalEnvironment` 使用 `subprocess.run` 在宿主机执行命令。

当前执行环境不是强隔离沙箱，图中的 Host Operating System 表明 Python 代码仍在本机权限范围内运行。

## Reflection 失败路径

Reflection 不是独立 Agent，也不是每轮都会运行。它由 `execute_bash` 的非零退出状态或执行错误触发，其分析过程同样通过 `call_llm()` 调用模型；生成的 Reflection 随后写入完整消息历史，供下一轮 Agent Loop 使用。

## 上下文管理

完整 `messages` 由 Agent 保留，用于任务状态和执行轨迹。每次模型调用前，`ContextManager` 基于完整历史创建一份 `Prepared Messages` 副本，保留固定上下文和最近执行块，并截断超长工具输出。

因此：

```text
LLM Context ≠ Trajectory
```

模型可以只接收当前必要的上下文，而 Trajectory 仍按独立的日志规则记录完整执行过程。

## 资源治理

`llm.py` 在每次真实响应后读取 API Usage，累计 Token，并通过 `pricing.py` 逐请求计算 Estimated Cost。预算判断由 Python Agent Runtime 执行，不由模型决定。

如果达到 Token 或成本上限，Agent 会在执行本次响应中的 Tool Call 之前安全停止；如果没有达到限制，则继续执行工具或进入下一轮。`max_iterations` 另外负责限制 Agent Loop 的最大轮数。

## 可观测性

Trajectory、Runtime Statistics、Token Usage、Estimated Cost 和 Context Statistics 是主控制流之外的可观测性旁路。每次任务最终生成独立的 `logs/run_*.json`，用于调试、复盘和项目展示。

## 当前架构边界

当前只实现了 `LocalEnvironment`。环境抽象为未来替换执行后端保留了位置，但 Docker Sandbox、RemoteEnvironment、Memory、Multi-Agent、RAG 和 IDE Plugin 均不属于当前已实现架构。
