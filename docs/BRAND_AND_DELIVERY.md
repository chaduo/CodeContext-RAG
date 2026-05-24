# Personal Brand and Delivery Plan

日期：2026-05-24

目标：让学习过程沉淀成可被面试官快速理解的公开资产，而不是只停留在本地实验。

## 1. 判断：是否值得做

值得做，但要轻量。

对实习应聘最有价值的不是炫酷个人网站，而是：

```text
可复现项目
清晰 README
连续 commit
真实实验指标
2-3 篇有深度技术复盘
能 3 分钟讲清楚的 demo
```

个人网站可以作为入口，但不应该成为主项目。

## 2. 优先级

### P0：每天必须做

```text
1. 至少一个有效 commit
2. 更新一个报告/实验结果
3. 记录一个可复现命令
4. 留下一句面试可讲结论
```

### P1：每周必须做

```text
1. 一篇周报
2. 一个 README 片段
3. 一个指标表
4. 一个失败 case 分析
```

### P2：W2 后再做

```text
个人网站
技术博客
demo 视频
GitHub Pages / Vercel 部署
```

## 3. 每日 Commit 规则

每天最多 2-3 个 commit，不要为 commit 而 commit。

推荐 commit 类型：

```text
docs: update day6 retrieval baseline report
eval: add typed code rag query set
feat: add ast metadata retrieval baseline
fix: repair eval set json schema
report: summarize ragflow hook findings
```

每天结束前检查：

```powershell
git status
git diff --stat
git add ...
git commit -m "..."
```

注意：

```text
不要提交 API key
不要提交 Docker 大文件
不要提交 __pycache__
不要提交临时截图原图，除非报告需要
```

## 4. GitHub 仓库展示结构

建议最终公开仓库名：

```text
codecontext-agent
```

或者：

```text
agentic-rag-codebase
```

仓库首页 README 必须回答：

```text
这个项目解决什么问题？
为什么普通 RAG 不够？
我改了什么？
怎么复现实验？
指标提升是多少？
失败 case 是什么？
下一步是什么？
```

README 推荐结构：

```markdown
# CodeContext-Agent

## Why

## Architecture

## Features

## Experiments

## Results

## Reproduce

## Reports

## Roadmap
```

## 5. 个人网站是否现在做

现在不急。

建议节奏：

```text
W1-W2：先把 GitHub 仓库和报告做好
W3：开始写第一篇博客
W4-W5：做个人网站
W6：挂 demo、指标图、项目时间线
W8：用于投递
```

## 6. 个人网站最小版本

网站只需要 4 个页面：

```text
Home
Projects
Blog
Timeline
```

### Home

展示一句话定位：

```text
I build code-aware RAG and coding agent systems with reproducible evaluation.
```

中文版本：

```text
我在构建面向代码仓库的 Agentic RAG 与安全代码编辑系统，并用可复现实验验证效果。
```

### Projects

每个项目一张卡：

```text
CodeContext-Agent
Mini Claude Code Experiments
RAGFlow AST Chunker
Lightweight SWE-bench Harness
```

每张卡包含：

```text
GitHub link
Report link
Key metrics
Demo link
```

### Blog

至少 3 篇：

```text
1. 为什么代码 RAG 需要 AST chunk，而不是普通 token chunk
2. 从 Hit@K 到 symbol_hit：如何评测代码检索
3. Coding Agent 的安全编辑：AST Guard + pytest harness
```

### Timeline

记录里程碑：

```text
2026-05 W1: Built AST metadata retrieval baseline
2026-05 W2: Integrated AST chunker into RAGFlow
2026-06 W4: Added patch harness and AST Guard
```

## 7. 社区数据怎么做

不要一开始追 Star。

短期更现实的指标：

```text
commit history
实验报告数量
可复现命令数量
评测 query 数量
demo 视频
博客阅读/点赞
issue / discussion 记录
```

Star 是结果，不是目标。

## 8. 每天我需要辅助你的方式

之后每天我会按这个固定检查：

```text
1. 今天对应计划哪一天？
2. 今天是否有一个可运行功能？
3. 今天是否有一个可复现实验？
4. 今天是否有报告或 Notion 记录？
5. 今天是否应该 commit？
6. 今天是否产生了面试可讲句子？
```

每天结束时输出：

```text
建议 commit message
今天可写入 README 的一句话
今天可写入简历/面试的指标或结论
明天第一步
```

## 9. 当前下一步

当前还没有 Git 仓库。

建议下一步：

```powershell
cd "d:\Desktop\研1\实习准备\agent开发\项目\agentic-rag"
git init
```

然后创建 `.gitignore`，排除：

```text
__pycache__/
*.pyc
.env
.venv/
node_modules/
*.log
```

第一次 commit 建议：

```text
chore: initialize agentic rag learning project
```

但是否初始化 Git，需要你确认后再做。
