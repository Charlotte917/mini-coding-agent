# Mini Coding Agent 完整 Bug Fix Demo

本 Demo 记录一次由 Mini Coding Agent 真实完成的多文件项目调试与修复过程。文中的执行顺序、测试结果、Git Diff 和运行统计均来自正式 Trajectory，不是预设或模拟流程。

## Demo 场景

示例项目位于：

```text
workspace/order_demo/
├── order.py
├── service.py
└── test_order.py
```

项目负责计算并格式化订单最终金额：

```text
商品单价 × 数量
→ 计算订单小计
→ 应用百分比折扣
→ 返回订单最终金额
```

初始代码可以正常导入和运行，但折扣计算存在业务逻辑错误：

```python
discount_amount = unit_price * discount_rate / 100
```

这段逻辑只根据单件商品价格计算折扣，没有将折扣应用到整个订单小计，因此在“多数量并带折扣”的组合场景中得到错误结果。

## 修复前测试

正式运行 Agent 前，人工执行测试确认初始状态：

```text
collected 3 items
2 passed
1 failed
```

失败用例：

```text
test_multi_quantity_discount_applies_to_every_item
```

对应业务输入与结果：

```text
unit_price = 40
quantity = 3
discount_rate = 10

期望：订单总额：108.00 元
实际：订单总额：116.00 元
```

这说明问题来自金额计算逻辑，而不是语法错误、导入失败或文件缺失。

## 用户任务

正式演示时输入给 Mini Coding Agent 的任务为：

```text
请检查 workspace/order_demo 项目。
先了解项目结构并运行测试，
定位导致测试失败的问题，
修复后重新运行测试验证。
确认测试通过后查看 git status 和 git diff，
最后告诉我问题原因、修改内容和验证结果。
```

## Agent 真实执行轨迹

以下过程严格按照正式 Trajectory 整理：

| 轮次 | Agent 操作 | 真实结果 |
|---:|---|---|
| 1 | `list_files(path="order_demo")` | 获取 Demo 项目结构 |
| 2 | `read_file(path="order_demo/order.py")` | 阅读订单金额计算逻辑 |
| 3 | `read_file(path="order_demo/service.py")` | 阅读业务服务与格式化逻辑 |
| 4 | `read_file(path="order_demo/test_order.py")` | 阅读三个测试场景及预期结果 |
| 5 | `execute_bash("python -m pytest order_demo/test_order.py -v")` | `1 failed, 2 passed`，触发 Reflection |
| 6 | `write_file(path="order_demo/order.py", ...)` | 修改订单折扣计算逻辑 |
| 7 | `execute_bash("python -m pytest order_demo/test_order.py -v")` | `3 passed` |
| 8 | `execute_bash("git status")` | 确认工作区修改状态 |
| 9 | `execute_bash("git diff order_demo/order.py")` | 查看本次业务代码的真实 Diff |
| 10 | 无 Tool Call | 输出最终修改报告 |

完整闭环为：

```text
Plan
→ 探索多文件项目
→ 阅读实现与测试
→ pytest 失败
→ Reflection
→ 修改代码
→ pytest 通过
→ git status
→ git diff
→ Final Answer
```

## Reflection

第5轮测试失败后，Agent 自动触发了一次 Reflection，而不是由开发者人工告诉它修改位置。

Reflection 的核心判断是：

```text
当前 discount_amount 使用 unit_price 计算，
只对单件商品应用了折扣。

多数量订单的折扣应该基于 subtotal 计算，
这样折扣才能作用于整个订单金额。
```

Agent 随后据此进入下一轮并修改 `order.py`。

## 代码修复

真实 Git Diff 为：

```diff
 subtotal = unit_price * quantity
-discount_amount = unit_price * discount_rate / 100
+discount_amount = subtotal * discount_rate / 100
 return round(subtotal - discount_amount, 2)
```

正确计算过程变为：

```text
subtotal = unit_price × quantity
discount = subtotal × discount_rate ÷ 100
total = subtotal - discount
```

Git Diff 显示，本次修复最终产生的有效业务代码变更仅为1行；Agent 实际通过 `write_file` 写入的是完整文件内容。

## 修复后验证

Agent 在第7轮主动重新执行：

```bash
python -m pytest order_demo/test_order.py -v
```

真实结果：

```text
collected 3 items
3 passed in 0.02s
```

后续人工从项目根目录再次运行：

```bash
python -m pytest workspace/order_demo/test_order.py
```

结果同样为3项测试全部通过。因此测试状态形成了明确对比：

```text
修复前：2 passed / 1 failed
修复后：3 passed
```

## Git 验证

测试通过后，Agent 真实调用了：

```bash
git status
git diff order_demo/order.py
```

正式 Trajectory 中的 `git diff` 明确确认核心业务修改只有：

```diff
-discount_amount = unit_price * discount_rate / 100
+discount_amount = subtotal * discount_rate / 100
```

演示运行时，`git status` 还显示了 `agent.py` 的 iteration-limit 修改。该修改由开发者在 Demo 运行前手动调整，并非 Agent 本次修复产生，之后已经单独提交。

因此，本次 Bug Fix 对业务代码的实际修改仅为：

```text
workspace/order_demo/order.py
```

## 运行统计

以下数据来自正式运行日志 `logs/run_20260827_214127_174622.json`：

| 指标 | 真实数据 |
|---|---:|
| Status | `success` |
| LLM Calls | 12 |
| Agent Iterations | 10 |
| Tool Calls | 9 |
| Reflections | 1 |
| Duration | 36.551 s |
| Input Tokens | 20,552 |
| Output Tokens | 763 |
| Total Tokens | 21,315 |
| Input Cost | 0.051380 RMB |
| Output Cost | 0.007630 RMB |
| Estimated Cost | 0.059010 RMB |
| Context Trim Events | 2 |
| Truncated Tool Outputs | 0 |

这里的 Cost 是根据项目价格配置计算得到的 **Estimated Cost（估算成本）**，不代表模型服务商的最终实际账单。

## 最终回答摘要

Agent 最终报告说明：

- 修改文件为 `order_demo/order.py`；
- 原因是折扣错误地基于单价计算；
- 修复方式是改为基于订单小计计算；
- 验证命令为 `python -m pytest order_demo/test_order.py -v`；
- 三项测试最终全部通过。

## 这个 Demo 证明了什么

本 Demo 展示的不只是“模型给出了一条修复建议”，而是一个真实的代码执行与验证闭环：

1. Agent 自主探索一个多文件 Python 项目；
2. 读取业务实现、服务代码和测试用例；
3. 使用 pytest 获得真实运行反馈；
4. 根据失败结果自动触发 Reflection；
5. 定位多数量订单中的业务逻辑错误；
6. 使用 `write_file` 修改真实代码文件；
7. 重新运行测试并确认修复成功；
8. 使用 Git Status 和 Git Diff 检查实际改动；
9. 输出包含原因、改动和验证结果的最终报告；
10. 同时记录 Trajectory、Token、Estimated Cost、Context 和运行状态。

其核心流程可以概括为：

```text
LLM Reasoning
→ Tool Execution
→ Observation
→ Reflection
→ Code Modification
→ Verification
→ Git-based Reporting
```
