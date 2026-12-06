# Token 路由优化

> **学习目标**：掌握 Token 路由优化策略，能够独立构建高效推理系统。

---

## 一、Token 路由概述

### 1.1 什么是 Token 路由

Token 路由是根据任务特征动态选择模型或推理策略，优化时延与成本。

**核心思想**：
- 简单任务 → 小模型/低资源
- 复杂任务 → 大模型/高资源
- 实时任务 → 本地推理
- 批量任务 → 云端异步

### 1.2 路由维度

| 维度 | 描述 | 决策依据 |
|---|---|---|
| **任务复杂度** | 简单/中等/复杂 | 任务类型、输入长度 |
| **时延要求** | 实时/批量 | 应用场景、用户期望 |
| **成本预算** | 高/中/低 | 业务预算、资源配额 |
| **数据隐私** | 公开/敏感 | 数据级别、合规要求 |

---

## 二、路由策略

### 2.1 基于任务复杂度的路由

```python
class ComplexityRouter:
    def __init__(self, models):
        self.models = models
    
    def route(self, prompt):
        """根据任务复杂度路由"""
        complexity = self._assess_complexity(prompt)
        
        if complexity < 0.3:
            # 简单任务 → 小模型
            return self.models["small"]
        elif complexity < 0.6:
            # 中等任务 → 中模型
            return self.models["medium"]
        else:
            # 复杂任务 → 大模型
            return self.models["large"]
    
    def _assess_complexity(self, prompt):
        """评估任务复杂度"""
        # 基于输入长度
        length_score = len(prompt) / 1000.0
        
        # 基于输入类型
        if any(kw in prompt.lower() for kw in ["写代码", "代码", "bug", "实现"]):
            code_score = 0.8
        elif any(kw in prompt.lower() for kw in ["翻译", "摘要", "总结"]):
            code_score = 0.5
        else:
            code_score = 0.3
        
        return 0.6 * length_score + 0.4 * code_score
```

### 2.2 基于时延要求的路由

```python
class LatencyRouter:
    def __init__(self, models):
        self.models = models
    
    def route(self, prompt, latency_required):
        """根据时延要求路由"""
        if latency_required < 100:  # 实时要求
            # 本地推理
            return self.models["local"]
        elif latency_required < 3000:  # 在线推理
            # 云端推理
            return self.models["cloud"]
        else:
            # 批量处理
            return self.models["batch"]
```

### 2.3 基于成本预算的路由

```python
class CostRouter:
    def __init__(self, models):
        self.models = models
    
    def route(self, prompt, budget):
        """根据成本预算路由"""
        if budget < 0.01:  # 低预算
            # 小模型
            return self.models["small"]
        elif budget < 0.1:  # 中预算
            # 中模型
            return self.models["medium"]
        else:
            # 大模型
            return self.models["large"]
```

---

## 三、智能路由

### 3.1 基于模型能力的路由

```python
class CapabilityRouter:
    def __init__(self, models):
        self.models = models
        self.capabilities = {
            "small": {"reasoning": 0.3, "code": 0.3, "general": 0.5},
            "medium": {"reasoning": 0.6, "code": 0.6, "general": 0.7},
            "large": {"reasoning": 0.9, "code": 0.9, "general": 0.9}
        }
    
    def route(self, prompt):
        """根据任务类型选择能力最强的模型"""
        task_type = self._classify_task(prompt)
        best_model = max(
            self.models.keys(),
            key=lambda m: self.capabilities[m].get(task_type, 0)
        )
        return self.models[best_model]
    
    def _classify_task(self, prompt):
        """任务类型分类"""
        if any(kw in prompt.lower() for kw in ["代码", "开发", "bug", "实现"]):
            return "code"
        elif any(kw in prompt.lower() for kw in ["推理", "逻辑", "分析"]):
            return "reasoning"
        else:
            return "general"
```

### 3.2 基于资源可用的路由

```python
class ResourceRouter:
    def __init__(self, models):
        self.models = models
        self.resource_monitor = ResourceMonitor()
    
    def route(self, prompt):
        """根据资源可用性路由"""
        tasks = self.resource_monitor.get_available_resources()
        
        if tasks["gpu_available"]:
            # GPU 可用 → 大模型
            return self.models["large"]
        elif tasks["cpu_available"]:
            # CPU 可用 → 中模型
            return self.models["medium"]
        else:
            # 无可用资源 → 排队
            return None
```

---

## 四、实现示例

### 4.1 简单路由网关

```python
class RoutingGateway:
    def __init__(self):
        self.router = ComplexityRouter()
        self.models = {
            "small": Qwen2.5-3B,
            "medium": Qwen2.5-7B,
            "large": Llama3-70B
        }
    
    def generate(self, prompt):
        """智能路由生成"""
        model = self.router.route(prompt)
        model_path = self._get_model_path(model)
        
        return self._generate_with_model(prompt, model_path)
    
    def _generate_with_model(self, prompt, model_path):
        """使用指定模型生成"""
        # 加载模型
        model = load_model(model_path)
        
        # 推理
        inputs = tokenizer.encode(prompt, return_tensors="pt")
        outputs = model.generate(inputs, max_length=2048)
        
        return tokenizer.decode(outputs[0])
```

### 4.2 多级路由系统

```python
class MultiLevelRouter:
    def __init__(self):
        self.primary_router = ComplexityRouter()
        self.secondary_router = LatencyRouter()
    
    def route(self, prompt, latency_required):
        """多级路由"""
        #  primary 路由
        primary = self.primary_router.route(prompt)
        
        #  secondary 路由
        secondary = self.secondary_router.route(prompt, latency_required)
        
        #  选择最优
        return self._select_best(primary, secondary)
```

---

## 五、总结

### 5.1 核心要点

1. **路由维度**：任务复杂度、时延要求、成本预算
2. **智能路由**：基于模型能力、资源可用性
3. **持续优化**：根据反馈优化路由策略

### 5.2 下一步

1. 扩展更多路由策略
2. 优化路由算法
3. 建立持续优化机制