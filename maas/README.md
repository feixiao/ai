# MaaS（Model as a Service）本地实验栈与企业顾问工具包

面向 **Apple Silicon（如 M4 Max 128GB）本地闭环演练** 与 **企业私有化/混合云 MaaS 顾问交付** 的一体化工作区。

## 目录结构

```text
maas/
├── consulting/                          # 企业顾问交付工具包
│   ├── 01_client_intake_checklist.md    # 客户需求、流量、合规与运维调研表
│   ├── 02_architecture_decision_tree.md # 路线决策树、2026 硬件选型与私有化劝退红线
│   ├── 03_poc_acceptance_template.md    # PoC 压测与效果回归验收报告模板
│   └── sizing_tco_calculator.py         # 零依赖 CLI：显存/KV Cache/并发/3年 TCO 测算
└── local-stack/                         # 本地最小生产 MaaS 实验栈
    ├── README.md                        # M4 Max 128GB 5 分钟拉起指南 + 4 大实验
    ├── docker-compose.yml               # LiteLLM Proxy + Postgres (+ 可选 Prometheus/Grafana)
    ├── litellm_config.yaml              # 本地 Qwen4-35B-A3B 主力 + 云端 Fallback + 限流
    ├── prometheus.yml                   # 监控采集配置
    ├── .env.example                     # 环境变量模板
    └── bench_maas.py                    # 零依赖并发拐点压测 & Prefix Cache 验证脚本
```

## 快速开始

1. **跑一次企业算力与 3 年 TCO 测算（零依赖）**：
   ```bash
   python3 maas/consulting/sizing_tco_calculator.py \
     --model qwen4-35b-a3b --gpu l40s-48g --concurrency 16 --ctx-len 32768 --daily-reqs 30000
   ```
2. **在 M4 Max 128GB 上拉起本地 MaaS 网关并压测**：
   见 [local-stack/README.md](local-stack/README.md)。
3. **本机 Qwen4-35B-A3B 引擎基线实测参考**：
   见 [llm-bench-splash-test/ANALYSIS.md](../llm-bench-splash-test/ANALYSIS.md)（含 200K 上下文 Prefix Caching 335× 提速与 Splash/DFlash2 对比）。
