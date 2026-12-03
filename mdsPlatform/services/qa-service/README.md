# 多模态问答服务

基于 [qa-capabilities.json](./qa-capabilities.json) 指定的 Qwen 视觉语言模型，为文本、图片及混合输入提供中文问答、产业链风险分析、客户需求评判和数据摘要能力。

服务由两个独立进程组成：vLLM 负责模型推理，FastAPI 负责请求校验、多模态消息组装、提示词选择和统一响应。

## 技术栈

| 组件 | 技术 |
|---|---|
| 问答接口 | Python 3.12 + FastAPI |
| 模型服务 | vLLM 0.17.0 |
| 视觉语言模型 | 以 `qa-capabilities.json` 的模型、修订与量化配置为准 |
| 接口协议 | OpenAI 兼容 Chat Completions |
| 部署方式 | 本地 Docker Compose 或 HPC Singularity/Apptainer + Slurm |

## 核心功能

| 功能 | 说明 |
|---|---|
| 通用问答 | 回答文本问题或分析用户提供的资料 |
| 图片问答 | 依据当前能力档位读取图片并回答问题 |
| 风险分析 | 输出总体判断、风险点、影响和应对建议 |
| 需求评判 | 评估需求价值、可行性和行动建议 |
| 数据摘要 | 提炼输入内容的主题、指标和异常点 |
| 检索意图路由 | 优先依据请求字段和输入形态选择检索类型，存在歧义时由当前 Qwen 模型判断 |
| 多模态 RAG | 支持文搜图、图搜文和双路检索，将命中内容作为来源送入问答模型 |
| 模拟后端 | 无 GPU 时使用 mock 模式验证接口链路 |

## 快速启动

完整数据空间使用 [本地启动说明](../../../deploy/portable/本地启动说明.md) 或 [通用 HPC 启动说明](../../../deploy/portable/通用HPC启动说明.md)。按对应流程准备模型与镜像、初始化独立实例及管理员，再启动 GPU 问答服务。模型目录由部署参数指定，版本与量化身份由 `qa-capabilities.json` 和模型清单核验。

本地页面入口为 `http://127.0.0.1:8888/data-space/index.html`；HPC 通过说明中的 SSH 隧道访问 `http://127.0.0.1:18888/data-space/index.html`。未登录时先进入登录封面，登录后选择当前授权数据范围，问答页为同一入口后的 `#qa`。

浏览器调用同源 `POST /api/data-space/qa`，后端校验访问范围并转发请求凭据；来源也经后端同源下载。不要为业务用户配置全局后端令牌。QA 和 vLLM 地址属于部署内部服务，不应假设浏览器电脑能直接访问 18081 或 8000 端口。下列服务 API 示例仅供已配置网络和鉴权的内部接口调试。

## 核心 API

### 健康检查

```text
GET /healthz    # FastAPI 存活状态
GET /health     # FastAPI、vLLM 和模型加载状态
GET /model      # vLLM 已加载模型
```

### 统一问答

```text
POST /api/v1/qa
```

接口同时接受 `application/json` 和 `multipart/form-data`。两种格式使用相同的字段名称、枚举和数值范围校验，并兼容 camelCase 与 snake_case。

纯文本示例：

```json
{
  "question": "请概括以下质检记录",
  "inputMode": "user_data_only",
  "taskType": "data_summary",
  "texts": ["抽检合格率下降，压缩机异响投诉增加"],
  "maxTokens": 256,
  "temperature": 0.2
}
```

图片示例：

```powershell
curl.exe -X POST http://localhost:18081/api/v1/qa `
  -F "question=请描述这张图片" `
  -F "inputMode=user_data_only" `
  -F "images=@C:/data/example.jpg"
```

## 输入模式

| 模式 | 行为 |
|---|---|
| `user_data_only` | 只使用用户提交的文本、上下文和图片 |
| `hybrid` | 同时使用用户数据和可用检索结果 |
| `question_only` | 只接收问题，不允许附带文本、上下文或图片 |

## 检索意图路由

检索路由采用“确定性规则优先、模型判断兜底”的方式。以下情况不会额外调用大模型：

- `user_data_only`、`retrievalMode=none` 或 `retrievalType=none`；
- 显式指定 `retrievalType`；
- 显式提供完整 `queryPlan`；
- 能由文字中的时序、几何、结构化或文本规则唯一确定专业计划；
- 问题明确包含“图搜文”“文搜图”“结合图片和文字检索”或“不检索”等表达；
- 使用 `bundle`，或请求缺少数据集和索引标识。

其余歧义请求由当前 Qwen 模型在规划器预算内执行结构化意图分析。纯文字不再一律路由到文搜图：模型只能输出受 schema、操作白名单、时间/单位口径和资源预算约束的 QueryPlan，不能执行意 SQL、Python 或文件操作。非法计划在 search-service 执行边界再次拒绝。

| `retrievalType` | 行为 |
|---|---|
| `auto` | 使用规则，必要时调用意图模型 |
| `none` | 不检索 |
| `text_to_image` | 使用问题文字检索相关图片及描述 |
| `image_to_text` | 使用上传图片检索相关文本 |
| `dual` | 同时执行文搜图和图搜文，使用 RRF 融合并按资产 ID 去重 |
| `professional` | 执行文本、视觉、结构化、时序、几何或有显式实体依赖的多检索器 QueryPlan |

v1.12 仅对完整可确定的规则计划跳过意图模型。例如“筛选 difficulty 等于 easy 的记录”会保留等值条件，“体积大于100cm3”会分开解析数值和单位。复杂纯文本同样可调用 Qwen；无法表达的否定/析取、缺少时间/指标/样本等情况要求澄清，不静默降级为无条件 CLIP 查询。

精确计算答案由程序绑定操作、指标、数值、单位、范围和口径后呈现，避免将样本数误写成均值或把 C 改写为 K；该核验不是通用事实真实性保证。专业视觉命中通过授权接口下载原图或当前索引的派生预览，经过图片预处理并遵守当前能力档位的图片数量、像素和上下文预算。预览失败会显式返回 `VISUAL_PREVIEW_UNAVAILABLE`，不会声称模型看到了图片。

专业检索返回证据粒度的 `SourceItem`，保留数据/索引版本、evidence ID、语义空间、locator、实体、时间范围、原始分数类型、事实、单位、计算口径、来源和质量标记。提示词区分已计算事实、近似匹配和解释性推断；程序会剔除不存在的引用，并在精确结论含证据未支持数值、否认已命中硬条件或否认已命中形态候选时，改为带来源的可核验事实或近似候选列表。

## 任务类型

| 类型 | 说明 |
|---|---|
| `general_qa` | 通用问答 |
| `chain_risk_analysis` | 产业链风险分析 |
| `demand_evaluation` | 客户需求综合评判 |
| `data_summary` | 数据综合摘要 |

## 请求字段

| 字段 | 默认值 | 说明 |
|---|---|---|
| `question` | 必填 | 问题和补充文字合计不得超过能力配置的 `maxUserCharacters`，并受实际 token 预算约束 |
| `inputMode` | `hybrid` | 输入模式 |
| `taskType` | `general_qa` | 任务类型 |
| `texts` | 空 | 文本依据数组 |
| `context` | 空 | 补充上下文 |
| `images` | 空 | multipart 图片字段 |
| `datasetId` | 空 | 单数据集兼容字段；与版本及索引一起确定冻结范围 |
| `versionId` | 空 | 单数据集兼容字段：数据集版本 UUID |
| `indexVersionId` | 空 | 单数据集兼容字段：READY 索引版本 UUID |
| `scopes` | 空 | 多数据集冻结范围数组，受当前 `maxDataScopes` 和逐范围授权校验约束 |
| `profile` | `standard` | 请求能力档位；必须由当前部署启用 |
| `useSearchService` | `true` | `auto` 模式是否优先使用在线检索服务 |
| `retrievalMode` | `auto` | 检索提供方：`auto/search_service/bundle/none` |
| `retrievalType` | `auto` | 检索类型：`auto/none/text_to_image/image_to_text/dual/professional` |
| `queryPlan` | 空 | 严格类型的专业计划；明确提供时意图模型调用次数为 0 |
| `topK` | `8` | 检索数量，范围 1～50 |
| `maxTokens` | 当前档位默认值 | 正整数，不能超过当前档位 `maxOutputTokens` |
| `temperature` | 服务默认值 | 采样温度，范围 0～2 |

## 响应结构

```json
{
  "answer": "模型回答",
  "confidence": 0.82,
  "sources": [],
  "processing_time_ms": 8200,
  "timestamp": "2026-09-06T06:11:00+00:00",
  "model": "<qa-capabilities.json 中的 model>",
  "meta": {
    "model_name": "<qa-capabilities.json 中的 model>",
    "confidence_source": "token_logprob_mean",
    "image_count": 1,
    "text_count": 0,
    "prompt_tokens": 236,
    "completion_tokens": 98,
    "total_tokens": 334,
    "request_id": "chatcmpl-...",
    "retrieval_type": "image_to_text",
    "intent_analysis_used": false,
    "intent_confidence": 1.0,
    "intent_reason": "请求明确指定检索类型",
    "planning_ms": 0.13,
    "retrieval_ms": 12.4,
    "generation_ms": 8187.0,
    "professional_timings_ms": {}
  },
  "task_type": "general_qa",
  "retrieval_mode": "none",
  "backend": "vllm",
  "notice": null,
  "retrieved": []
}
```

置信度优先根据生成 token 的平均概率计算；vLLM 未返回 logprobs 时，使用来源相关度进行保守估计。该值用于辅助展示，不等同于经过校准的事实正确率。`retrieval_support`、`data_quality` 与 `fact_confidence_source` 分开表示检索支持、数据质量和事实核验来源。

当请求没有任何参考依据时，服务不会返回虚构的 `[来源n]` 标记。

专业问答会把裸 `[2]` 等标记规范为有效的 `[来源2]`，并剔除越界引用；无精确来源支撑的尺寸或单位数值不会作为已核验事实输出。`NEEDS_TIMEZONE_MAPPING`、`NEEDS_UNIT_MAPPING`、`TARGET_ENTITY_REQUIRED`、`NO_DATA` 等精确计算状态会转成明确的受限回答。真实关系缺失时，只能报告上游几何候选，不生成关联设备的趋势结论；证据冲突也会明确披露。

显式或模型生成的专业查询计划在提交检索前再次校验：未知字段、无来源时区或倒置的时间边界返回 `NEEDS_CLARIFICATION`，不交给检索器猜测口径。

## 能力档位与运行配置

[qa-capabilities.json](./qa-capabilities.json) 是模型身份、输入输出预算及硬件档位的配置来源。`model`、`modelRevision` 和 `quantization` 确定模型版本；`profiles` 定义上下文、用户 token、默认/最大输出、图片像素、并发与处理期限，通用字段定义字符、附件、图片数量及数据集范围上限。

`core/request_budget.py` 根据 `MDS_QA_RUNTIME_PROFILE` 决定当前服务启用的档位，并在请求中检查输出和总处理预算。后端、QA 服务和 vLLM 启动器必须使用相匹配的能力配置；修改旧环境变量不能绕过这些校验。

| 配置 | 作用 |
|---|---|
| `MDS_QA_RUNTIME_PROFILE` | 当前部署能力档位，默认 `standard`；更长档位须由部署资源和启动器共同支持 |
| `VLLM_BASE_URL`、`VLLM_API_KEY` | 内部推理地址及服务鉴权，由部署入口配置 |
| `LLM_BACKEND` | 默认 `vllm`；`mock` 仅供接口连通性检查，不能证明真实模型回答质量 |
| `BACKEND_BASE_URL`、`SEARCH_SERVICE_BASE_URL` | 部署内业务后端及检索服务地址 |
| `MM_INTERNAL_TOKEN` | 服务间鉴权，由部署入口生成并保护，不能当作业务数据授权 |

真实输入还须满足 tokenizer 计算后的上下文预算；字符数未超限不代表一定可容纳全部文本、图片、证据和输出。模型权重不随代码仓库提交，部署准备与资源要求以当前启动说明为准。

## 项目结构

```text
qa-service/
├── app.py                    # FastAPI 入口
├── api/routes/               # 问答和健康检查接口
├── adapters/                 # vLLM 及可选数据客户端
├── core/config.py            # 环境配置与当前能力档位
├── schemas/                  # 请求和响应模型
├── services/                 # 提示词、问答编排和可选检索
│   ├── intent_analyzer.py    # Qwen 检索意图分析
│   └── retrieval_planner.py  # 快路径规则与检索计划
├── Dockerfile               # 与 search-service 一致的服务镜像入口
├── requirements.txt         # 问答服务运行依赖
└── .dockerignore            # 排除模型权重及本地缓存
```
