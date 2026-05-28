# Eval Harness

W5 最小 harness。

case 结构：

```text
case_xxx/
  issue.md
  repo_before/
  tests/
```

当前 harness 使用 Python 标准库 `unittest`，避免额外依赖。后续可以替换为 `pytest`。

## Run Suite

```powershell
conda activate fastapi-rag
cd 项目/agentic-rag
python agent-lab/run_suite.py --output reports/W5_SUITE_RESULT.json
```

当前 case：

```text
case_001_safe_divide
case_002_normalize_username
```
