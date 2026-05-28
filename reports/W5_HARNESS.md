# W5 AST Guard + Lightweight Harness

日期：2026-05-25

## 1. 目标

> 从“Agent 能生成代码”升级到“Agent 生成的代码可以被自动验证”。

## 2. 最小实现

新增：

```text
eval-harness/
agent-lab/
```

Harness 当前支持：

- 复制 `repo_before` 到临时目录。
- 应用 patch 前调用 AST Guard。
- 运行 `python -m unittest discover -s tests`。
- 输出 JSON 结果。

## 3. 指标

当前 case 数：

```text
cases = 3
```

本轮结果：

```text
no_rag:
  patch_generated = false
  tests_ok = false

grep_agent:
  simple explicit-symbol cases pass
  ambiguous keyword case fails

token_rag:
  patch_generated = true
  guard_ok = false
  guard_reason = syntax error: expected ':' at line 2

ast_rag:
  patch_generated = true
  guard_ok = true
  tests_ok = true
```

单 case 汇总：

```text
patch_apply_rate = 1/2
test_pass_rate = 1/3
bad_patch_block_rate = 1/1
```

说明：

> token_rag 生成的坏语法 patch 没有写入文件，说明 AST Guard 能在测试前拦截明显坏 patch；ast_rag 生成的 patch 通过 Guard 和 unittest，说明 Harness 已经能做端到端验收。

## 4. Suite 结果

运行命令：

```powershell
python agent-lab/run_suite.py --output reports/W5_SUITE_RESULT.json
```

结果摘要：

```text
total_runs = 12
patch_generated = 9/12
patch_apply_rate = 8/9
test_pass_rate = 5/12
bad_patch_block_rate = 1/1
```

按模式：

| Mode | Cases | Patch generated | Guard blocked | Tests passed |
|---|---:|---:|---:|---:|
| no_rag | 3 | 0 | 0 | 0 |
| grep_agent | 3 | 3 | 0 | 2 |
| token_rag | 3 | 3 | 1 | 0 |
| ast_rag | 3 | 3 | 0 | 3 |

重要观察：

> `case_002_normalize_username` 中，token_rag 的 patch 语法正确，因此 AST Guard 放行，但测试失败。这说明 AST Guard 负责拦截结构和语法风险，Harness 负责验证行为正确性，两者不能互相替代。

> `case_003_display_name_fallback` 中，grep_agent 能看到包含 `Guest`、`Profile summary`、`nickname` 等关键词的文件，但缺少 symbol 级候选目标，优先修改了看起来相关的 `display_templates.py`，测试仍然失败；ast_rag 则直接命中 `user_profile.py::prepare_display_name` 并通过测试。这说明对带 grep/read file 能力的 Mini Claude Code，RAG 的价值不是替代工具，而是在工具调用前提供更可靠的候选编辑点。

## 5. 面试可讲点

> Coding Agent 不能只看是否生成了 patch，还要验证 patch 是否语法正确、是否保留关键结构、是否通过测试。我做了一个轻量 harness，把 AST Guard 放在写入前，把测试结果作为最终验收信号。同时我没有把 baseline 设成完全无工具的弱 Agent，而是加入了 grep_agent，对比说明 RAG 对工具型 Agent 的价值在于更早、更准地提供 `file/symbol/lines` 编辑候选。
