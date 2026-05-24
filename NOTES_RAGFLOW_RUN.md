# RAGFlow 本地跑通记录

> 日期：2026-05-22  
> 目标：RAGFlow 本地可用，完成第一批文档上传和问答记录。  
> 主线：RAGFlow 二开是主项目；自建 RAG 只做 baseline。

---

## 1. 当前状态

| 项 | 状态 | 备注 |
|---|---|---|
| RAGFlow 代码 | 已克隆 | `项目/ragflow-fork` |
| RAGFlow commit | 已记录 | `f4e63ef33` |
| Docker | 已可用 | `Docker version 29.4.3` |
| Docker Compose | 已可用 | `docker-compose v5.1.3` / Docker 插件 v5.1.4 |
| 本地启动 | 已完成 | `http://localhost` 返回 200 |
| 测试文档 | 已准备 | `项目/agentic-rag/test_docs/code_agent/` |
| 问答记录 | 待补充 | RAGFlow 启动后记录至少 5 条 |

---

## 2. 官方要求摘录

来自当前克隆的 RAGFlow README：

- RAM >= 16 GB
- Docker >= 24.0.0
- Docker Compose >= v2.26.1
- 默认镜像版本：`v0.25.5`
- 默认 HTTP 端口：`80`
- 当前 `.env` Web 端口：`SVR_WEB_HTTP_PORT=80`
- 当前 `.env` API 端口：`SVR_HTTP_PORT=9380`
- 当前 `.env` Admin 端口：`ADMIN_SVR_HTTP_PORT=9381`
- 配置文件：`docker/.env`
- 启动文件：`docker/docker-compose.yml`

当前仓库的 docker 目录中已有 `.env`，不需要从 `.env.example` 复制。

---

## 3. 今天执行过的命令

```powershell
cd "d:\Desktop\研1\实习准备\agent开发\项目"
git clone https://github.com/infiniflow/ragflow.git ragflow-fork
```

结果：

```text
RAGFlow 已成功克隆到 项目/ragflow-fork
当前 commit: f4e63ef33
```

检查 Docker：

```powershell
docker --version
docker compose version
```

结果：

```text
初始状态：docker 命令不可用。
安装 Docker Desktop 后：
Docker version 29.4.3
docker-compose version v5.1.3
```

判断：

```text
Docker Desktop 安装后可用。普通沙箱下 docker compose 子命令有权限/路径问题，提升权限后 Docker Engine 可连接。
```

---

## 4. 实际启动命令

### 4.1 预拉取依赖镜像

Docker Hub 直连拉取 `elasticsearch:8.11.3` 失败：

```text
failed to resolve reference "docker.io/library/elasticsearch:8.11.3": EOF
```

使用华为云 DDN 镜像源预拉取并打 tag：

```powershell
docker pull swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/library/elasticsearch:8.11.3
docker tag swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/library/elasticsearch:8.11.3 elasticsearch:8.11.3

docker pull swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/library/mysql:8.0.39
docker tag swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/library/mysql:8.0.39 mysql:8.0.39

docker pull swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/valkey/valkey:8
docker tag swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/valkey/valkey:8 valkey/valkey:8

docker pull swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/pgsty/minio:RELEASE.2026-03-25T00-00-00Z
docker tag swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/pgsty/minio:RELEASE.2026-03-25T00-00-00Z pgsty/minio:RELEASE.2026-03-25T00-00-00Z
```

### 4.2 修改 RAGFlow 镜像源

将 `docker/.env` 中：

```text
RAGFLOW_IMAGE=infiniflow/ragflow:v0.25.5
```

改为：

```text
RAGFLOW_IMAGE=swr.cn-north-4.myhuaweicloud.com/infiniflow/ragflow:v0.25.5
```

### 4.3 解决 MySQL 端口冲突

首次启动失败：

```text
ports are not available: exposing port TCP 0.0.0.0:3306
```

原因：

```text
宿主机已有 MySQL 占用 3306。
```

解决：

将 `docker/.env` 中：

```text
EXPOSE_MYSQL_PORT=3306
```

改为：

```text
EXPOSE_MYSQL_PORT=13306
```

容器内部仍使用 `MYSQL_PORT=3306`，不影响 RAGFlow 服务之间通信。

### 4.4 解决 tiktoken 下载失败

RAGFlow 主容器启动时报错：

```text
HTTPSConnectionPool(host='openaipublic.blob.core.windows.net', port=443)
Max retries exceeded with url: /encodings/cl100k_base.tiktoken
```

原因：

```text
容器启动时 tiktoken 需要下载 cl100k_base.tiktoken，但当前网络无法访问 openaipublic.blob.core.windows.net。
```

临时本地补丁：

- 修改 `common/token_utils.py`
- `tiktoken.get_encoding("cl100k_base")` 失败时 fallback 到 `len(text) // 4` 的近似 token 计数
- 在 `docker/docker-compose.yml` 中将本地文件挂载进容器：

```yaml
- ../common/token_utils.py:/ragflow/common/token_utils.py
```

说明：

```text
这是本地开发补丁，用于 Day 4 跑通 UI。后续网络可用或能预置 tiktoken 缓存后，应恢复精确 token 统计。
```

### 4.5 启动服务

执行：

```powershell
cd "d:\Desktop\研1\实习准备\agent开发\项目\ragflow-fork\docker"
docker compose -f docker-compose.yml up -d
```

查看日志：

```powershell
docker logs -f docker-ragflow-cpu-1
```

访问：

```text
http://localhost
```

补充端口：

```text
Web:   http://localhost
API:   http://localhost:9380
Admin: http://localhost:9381
MCP:   http://localhost:9382
```

如果 80 端口被占用，后续需要修改：

```text
docker/.env 中的 SVR_WEB_HTTP_PORT
```

---

## 5. Docker 阻塞处理清单

优先做：

- [ ] 安装 Docker Desktop for Windows
- [ ] 启动 Docker Desktop
- [ ] 确认 WSL2 后端可用
- [ ] 重新打开 PowerShell / VS Code 终端
- [ ] 执行 `docker --version`
- [ ] 执行 `docker compose version`

如果镜像拉取慢：

- [ ] 查看 `docker/.env` 中 `RAGFLOW_IMAGE` 注释
- [ ] 按 README 说明切换华为云或阿里云镜像

如果内存不足：

- [ ] Docker Desktop 分配内存 >= 16GB
- [ ] 暂停其他大内存程序
- [ ] 仍失败则改用云服务器/AutoDL 跑 RAGFlow

---

## 6. 第一批测试文档

建议使用代码场景，和 W2 的 AST Chunker 串起来。

目录：

```text
项目/agentic-rag/test_docs/code_agent/
```

建议上传文件：

| 文件 | 用途 |
|---|---|
| `README.md` | 项目整体说明 |
| `agent.py` | Agent 主循环和上下文压缩 |
| `memory.py` | 长期记忆召回 |
| `tools.py` | 工具定义和执行 |
| `session.py` | 会话保存与恢复 |
| `guard.py` | Day 3 AST Guard 实验 |
| `ast_chunker.py` | Day 3 AST Chunker 实验 |

---

## 7. 第一批问答清单

RAGFlow 启动并上传文档后，至少问 5 条：

| ID | 问题 | 预期来源 | RAGFlow 回答是否合理 | 备注 |
|---|---|---|---|---|
| q001 | 这个项目的 Agent 主循环在哪里？ | `agent.py` | 待补 | |
| q002 | 工具调用结果是如何进入下一轮上下文的？ | `agent.py` / `tools.py` | 待补 | |
| q003 | memory.py 负责什么？ | `memory.py` | 待补 | |
| q004 | session.py 如何保存和恢复会话？ | `session.py` | 待补 | |
| q005 | AST Guard 做了哪些编辑前安全检查？ | `guard.py` | 待补 | |
| q006 | AST Chunker 输出了哪些 metadata？ | `ast_chunker.py` | 待补 | |
| q007 | 上下文压缩分为哪几层？ | `agent.py` / `manager.py` | 待补 | |
| q008 | 为什么代码 RAG 更适合 AST 结构化切块？ | `ast_chunker.py` | 待补 | |

---

## 8. 问答记录

RAGFlow 跑通后按这个格式补：

### Q1

问题：

```text

```

回答摘要：

```text

```

引用来源：

```text

```

我的判断：

```text
合理 / 部分合理 / 不合理
原因：
```

---

## 9. 今日结论

当前已完成：

- RAGFlow 代码克隆
- 官方启动要求确认
- Docker 阻塞定位
- Day 4 记录文档初始化
- 测试文档与问答清单规划

当前阻塞：

```text
本机 Docker 命令不可用，无法执行 docker compose up。
```

下一步：

```text
进入 http://localhost，完成注册/登录，上传第一批代码文档并记录至少 5 条问答结果。
```
