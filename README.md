# Mini Coding Agent：轻量级代码智能体

这是一个用于学习和实践 Coding Agent 核心机制的轻量级项目。

用户通过命令行输入代码任务后，Agent 可以借助大模型和 Tool Calling 完成任务规划、代码搜索、文件读取、程序执行、问题定位、代码修改、重新验证、Git Diff 检查以及最终修改报告生成。

本项目重点展示一个 Coding Agent 从“理解任务”到“执行并验证”的完整闭环，以及围绕 Agent 构建的安全限制、运行统计、资源预算和上下文管理机制。它不是生产级 SWE Agent，也不用于完全替代开发者。

## 项目简介

Mini Coding Agent 实现了一个基于 OpenAI-compatible API 的本地代码智能体，其核心工作流程可以概括为：

```text
理解任务 → 检查代码 → 执行程序 → 定位问题 → 修改代码 → 重新验证 → 总结结果
```

除了基本的工具调用能力，项目还加入了路径保护、命令白名单、执行超时、Agent 循环上限、Token 与成本统计、资源预算、运行轨迹记录和确定性上下文裁剪等工程机制。

## 已实现功能

### Agent 核心流程

- **任务规划（Planning）**：执行任务前生成简短计划。
- **Agent Loop**：让模型持续判断下一步操作，直到任务完成或触发资源限制。
- **Tool Calling**：解析并执行模型返回的结构化工具调用。
- **Reflection**：命令执行失败后分析原因，并为下一轮调整策略。
- **Git 修改报告**：任务结束前可查看 `git status` 和 `git diff`，总结代码改动。

### 工作区工具

- `list_files`：查看 `workspace/` 内的文件和目录。
- `search_files`：递归搜索常见文本和代码文件。
- `read_file`：读取工作区中的 UTF-8 文件。
- `write_file`：在工作区中写入完整文件内容。
- `execute_bash`：执行受限的 Python、pytest 和只读 Git 命令。

发送给大模型的工具说明保存在 `TOOLS` 中；Python 程序真正执行工具时通过 `TOOL_REGISTRY` 查找函数。两者分别对应“给模型看的工具菜单”和“给程序使用的函数映射”。

### 运行治理

- 最大 Agent Loop 执行轮数。
- 统计 Planning、Agent Loop 和 Reflection 的全部模型调用。
- 从 API Usage 中累计输入、输出和总 Token。
- 根据集中配置的模型价格逐请求估算人民币成本。
- 支持总 Token 和估算成本预算。
- 支持 `success`、`max_iterations`、`token_limit`、`cost_limit` 和 `error` 等结束状态。
- 对长任务进行确定性的上下文管理。

### 可观测性

- 每次任务生成一份独立 JSON 运行轨迹。
- 记录任务、计划、工具调用、工具结果、Reflection、最终回答和时间信息。
- 记录 LLM Calls、Iterations、Tool Calls 和 Reflections。
- 记录 Token Usage、Estimated Cost 和 Context Statistics。
- 对疑似敏感字段进行脱敏，并限制超长日志内容。

## 工作原理

```mermaid
flowchart TD
    U[用户任务] --> P[任务规划]
    P --> C[上下文管理]
    C --> L[大模型决策]
    L -->|工具调用| R[工具注册表]
    R --> T[工作区工具]
    T --> E[本地执行环境]
    T --> O[执行结果]
    E --> O
    O -->|继续处理| C
    O -->|命令执行失败| F[反思与策略调整]
    F --> C
    L -->|任务完成| G[验证与 Git Diff]
    G --> A[最终回答]
```

每次模型调用完成后，系统都会累计 Token 和估算成本，并检查当前资源预算。如果本次响应使预算达到上限，Agent 会在执行模型返回的 Tool Call 之前安全停止。

当 `execute_bash` 返回非零退出状态时，Agent 会触发一次 Reflection。模型根据任务、计划、历史操作和错误结果分析失败原因，再进入下一轮执行。

## 项目架构

项目将 Agent 编排、工具安全策略和命令执行环境分开：

> 更完整的模块关系、控制流和可观测性旁路，请查看 [ARCHITECTURE.md](ARCHITECTURE.md)。

```text
命令行入口
 └─ CodingAgent
     ├─ Planning / Agent Loop / Reflection
     ├─ Context Management
     ├─ Budget Control / Runtime Statistics
     ├─ LLM Client
     │   ├─ Token Usage
     │   └─ Estimated Cost
     └─ Tool Registry
         └─ Tools / Safety Policy
             └─ LocalEnvironment
                 └─ subprocess
```

`execute_bash` 负责命令白名单、参数解析、路径检查和工作目录设置；`LocalEnvironment` 只负责执行已经通过安全检查的参数列表。这一边界为未来增加其他执行环境预留了扩展位置。

## 项目结构

```text
.
├── main.py                # 命令行入口。
├── agent.py               # Planning、Agent Loop、Reflection、预算检查和最终报告。
├── llm.py                 # 模型调用、Token 统计和估算成本累计。
├── tools.py               # 文件工具、安全策略、Tool Schema 和 Tool Registry。
├── environment.py         # LocalEnvironment 与本地 subprocess 执行。
├── context_manager.py     # 确定性上下文裁剪和工具调用块保护。
├── trajectory.py          # 单次任务的 JSON 轨迹记录和敏感信息处理。
├── pricing.py             # 集中管理模型价格阶梯和成本计算。
├── config.py              # 环境变量和运行参数配置。
├── workspace/             # Agent 允许读取、修改和执行的工作目录。
└── logs/                  # 自动生成的任务轨迹，已被 Git 忽略。
```

## 快速开始

### 1. 安装依赖

进入项目目录后执行：

```bash
python -m pip install -r requirements.txt
```

### 2. 配置模型接口

将 `.env.example` 复制为 `.env`，然后填写自己的 API 配置：

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=your_base_url
OPENAI_MODEL=qwen3-max
```

项目的 `.gitignore` 已经排除 `.env`，请勿将真实密钥提交到 Git 仓库。

当前 `pricing.py` 配置了 `qwen3-max` 的估算价格。Estimated Cost 仅用于工程统计，实际账单仍以模型服务商控制台为准，可能受到免费额度、活动价格和其他计费策略影响。

### 3. 准备工作区

将希望 Agent 检查的代码或测试文件放入：

```text
workspace/
```

所有文件工具都受到工作区路径限制。

### 4. 启动程序

```bash
python main.py
```

输入任务示例：

```text
请检查 workspace 中的代码并定位 Bug，
修复后重新运行验证，最后告诉我修改了什么。
```

## 示例流程

```text
用户任务
  ↓
生成计划
  ↓
search_files / read_file
  ↓
execute_bash
  ↓
发现执行失败
  ↓
Reflection
  ↓
write_file
  ↓
重新执行并验证
  ↓
git status / git diff
  ↓
生成最终修改报告
```

具体工具顺序由模型根据任务和执行结果动态决定。

## 完整 Bug Fix Demo

项目已经完成一次由 Mini Coding Agent 真实执行的端到端 Bug 修复演示，覆盖多文件探索、pytest 失败、Reflection、代码修改、重新验证、Git Diff 与运行统计。

详细过程与真实数据请查看：[完整 Bug Fix Demo](DEMO.md)。

## 安全与资源控制

当前实现包含以下保护措施：

- 文件路径经过解析，拒绝访问 `workspace/` 之外的文件。
- 命令白名单仅允许工作区 Python 脚本、pytest、`git status` 和 `git diff`。
- 拒绝管道、重定向和多命令拼接。
- 使用参数列表执行命令，不使用 `shell=True`。
- 本地命令默认设置30秒超时。
- `max_iterations` 防止 Agent Loop 无限运行。
- `MAX_TOTAL_TOKENS` 和 `MAX_COST_RMB` 可限制单次任务的资源消耗。
- Token 或成本达到上限后，不再执行当前响应中的 Tool Call。
- 两项预算默认值均为 `None`，即默认关闭。

> **重要说明：** `LocalEnvironment` 仍然在宿主机上执行通过检查的命令，它不是强隔离环境，也不是真正的安全沙箱。被允许执行的 Python 程序仍然拥有当前 Python 进程的系统权限，因此请只对可信代码和可信工作区使用本项目。

## 可观测性

每次运行都会在 `logs/` 中生成独立 JSON 文件，记录任务、计划、执行轮次、工具调用、Reflection、最终回答、结束状态和运行统计。

统计字段包括：

```text
llm_calls
iterations
tool_calls
reflections
input_tokens
output_tokens
total_tokens
input_cost_rmb
output_cost_rmb
estimated_cost_rmb
context_trim_events
truncated_tool_outputs
status
```

日志模块会对常见 API Key 和敏感字段进行脱敏。超长日志内容还会使用独立的安全截断，避免单个轨迹文件无限增长。

## 上下文管理

Agent 在任务执行期间保留完整工作历史，但不会把无限增长的历史全部发送给模型。

每次调用模型前，`ContextManager` 会创建一份独立副本，并执行以下处理：

- 始终保留 System Prompt、原始用户任务和当前计划。
- 保留最近的 interaction blocks。
- 对超长 Tool Result 同时保留开头和结尾，截断中间内容。
- 将 Assistant Tool Call 与对应的全部 Tool Results 作为一个完整块处理。
- 超过消息数量阈值时，优先删除最早的非固定历史块。

上下文管理使用确定性规则，不会额外调用大模型。发送给模型的 Context 与用于调试复盘的 Trajectory 是两条不同的数据路径。

## 当前限制

- 当前主要面向单用户、本地命令行场景。
- 代码通过 `LocalEnvironment` 在宿主机执行，没有容器隔离。
- 尚未实现完整依赖环境的自动创建和复现。
- 不具备跨任务的长期 Memory。
- Context Management 采用确定性裁剪，没有使用 LLM Summary。
- 工具集合和命令白名单仅覆盖基础本地开发流程。
- 模型价格需要手动维护，Estimated Cost 可能与服务商最终账单不同。

## 后续计划

- 增加基于 Docker 的代码执行沙箱。
- 扩展可配置的执行环境后端。
- 抽象不同模型服务商的调用方式和价格配置。
- 为长任务增加上下文总结能力。
- 建立可重复运行的 Benchmark 与 Evaluation。
- 优化命令行交互和配置体验。
- 增加依赖安装与测试环境准备流程。

以上内容均为后续计划，当前版本尚未实现。

## 项目边界

Mini Coding Agent 是一个面向学习和作品集展示的 Coding Agent 实现，适合用于理解 Agent 编排、Tool Calling、代码执行闭环、可观测性、安全边界与资源治理。

它目前不是生产级系统，不是强隔离代码执行平台，也不应自动处理来源不可信的代码仓库。
