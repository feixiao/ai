# M4 Max 128GB 本地最小生产 MaaS 实验栈

用本机已有的 **LM Studio / Splash / `mlx_lm.server`（跑 `Qwen4-35B-A3B`）** 作为底层推理节点，上面套一层企业生产标准的 **LiteLLM AI 网关 + Postgres（虚拟 Key / 限流 / 预算 / Fallback）+ 可选 Prometheus/Grafana 监控**。

---

## 一、5 分钟启动

### 0. 一键脚本（推荐）

```bash
cd maas/local-stack
./start.sh    # 启动 LM Studio + 模型 + LiteLLM + Postgres
./status.sh  # 查看运行状态与健康检查
./stop.sh    # 一键停止所有服务
```

**重要安全提示**：
- 首次启动前请确保 LM Studio 的 **Serve on Local Network** 已关闭（仅监听 `127.0.0.1:1234`），避免局域网未授权访问。
- 对外输出 token 时，**始终使用 LiteLLM 网关地址**（`http://<你的 LAN IP>:4000/v1`），不要直接暴露 LM Studio 端口。
- 生产环境请务必修改 `.env` 中的 `LITELLM_MASTER_KEY` 和 `LITELLM_SALT_KEY`。

### 1. 确保宿主机本地推理服务已开启
三选一（默认按 LM Studio 端口 `1234` 配好）：
- **LM Studio（推荐，本机已有 `unsloth/qwen4-35b-a3b`）**：打开 LM Studio → 加载 `unsloth/qwen4-35b-a3b` → 启动 Local Server（端口 `1234`）。使用 **Docker Desktop** 时保持 **Serve on Local Network 关闭**（容器仍可通过 `host.docker.internal:1234` 访问宿主机回环，避免局域网绕过网关直连）；若使用 Colima 等纯桥接网络导致容器不通，再配合防火墙放通。
- **Splash CLI**：`splash serve --model unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M`（端口 `8000`，将 `.env` 中 `LOCAL_LMSTUDIO_BASE` 改为 `http://host.docker.internal:8000/v1`）。
- **MLX（可选轻量副模型）**：
  ```bash
  mlx_lm.server --model mlx-community/Qwen2.5-3B-Instruct-4bit --host 0.0.0.0 --port 8080
  ```

### 2. 拉起 AI 网关
```bash
cd maas/local-stack
cp .env.example .env

# 启动网关 + Postgres（监听 http://127.0.0.1:4000）
docker compose up -d

# 如需同时启动 Prometheus (:9090) + Grafana (:3000，admin/admin)：
docker compose --profile observability up -d
```

### 3. 冒烟验证
```bash
python3 bench_maas.py --mode health
```
也可直接打开 LiteLLM 管理台：`http://127.0.0.1:4000/ui`（用 `.env` 中的 `LITELLM_MASTER_KEY` 登录）。

---

## 二、4 个必做的“顾问级”本地实验

### 实验 1：签发虚拟部门 Key + 设预算与 TPM 限流
```bash
curl -s http://127.0.0.1:4000/key/generate \
  -H "Authorization: Bearer sk-maas-local-master" \
  -H "Content-Type: application/json" \
  -d '{
    "key_alias": "dept-sales-test",
    "models": ["corp-chat"],
    "max_budget": 10.0,
    "rpm_limit": 5,
    "tpm_limit": 20000
  }' | python3 -m json.tool
```
拿返回的 `key` 跑并发压测，观察超出 5 RPM 时网关如何返回 `HTTP 429` 保护后端 GPU。

### 实验 2：并发拐点压测（直接生成 PoC 表格）
```bash
python3 bench_maas.py \
  --mode concurrency \
  --base-url http://127.0.0.1:4000/v1 \
  --api-key sk-maas-local-master \
  --model corp-chat \
  --levels 1,2,4,8 \
  --max-tokens 256
```
*(若想绕过网关直接测 LM Studio 基线，把 `--base-url` 改为 `http://127.0.0.1:1234/v1`、`--model` 改为 `unsloth/qwen4-35b-a3b`。)*

### 实验 3：Prefix Caching 收益实测
```bash
python3 bench_maas.py \
  --mode prefix-cache \
  --base-url http://127.0.0.1:4000/v1 \
  --model corp-chat \
  --prefix-tokens 6000
```
对比 Cold 与 Warm 的 TTFT，直观量化前缀缓存对 Agent/RAG 场景的价值。

### 实验 4：主模型宕机 Fallback 演练
1. 在 `.env` 中填入有效的 `DEEPSEEK_API_KEY`，执行 `docker compose up -d` 重载。
2. 正常请求 `corp-chat`（走本地 `Qwen4-35B-A3B`）。
3. 暂停 LM Studio Local Server，再次请求 `corp-chat`——确认业务代码完全不改，网关自动切到云端 `corp-cloud-fallback`。

---

## 三、M4 Max 128GB 显存放宽提示（可选）

macOS 默认 GPU wired memory 上限为总内存 75%（~96GB）。若需同时加载超大模型 + 多副模型，可临时调至 108GB（重启失效，至少给系统留 20GB）：
```bash
sudo sysctl iogpu.wired_limit_mb=110592
```
