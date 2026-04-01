# Phase 03 NLP Orchestration Design

## Goal

为电影口碑分析系统补齐可运行的领域情感分析能力：通过 Redis + Celery 建立独立于 FastAPI 的后台分析队列，使用 Jieba 和 SnowNLP 完成评论关键词提取与情感标签写回，并在前端 `/nlp` 页面展示按电影聚合的分析进度。

本阶段采用 `B1` 方案：

- 在线分析链路只负责加载并使用已经训练好的领域模型
- 领域模型训练通过离线 CLI 完成
- 若训练模型缺失，系统自动回退到原生 `SnowNLP + 领域纠偏词表`

## Scope

### In Scope

- 在 `docker-compose.yml` 中新增 Redis 服务
- 建立独立的 Celery NLP Worker 进程
- 提供 FastAPI 启动分析与查询进度接口
- 建立基于策略模式的情感分析器接口与 SnowNLP 实现
- 使用 Jieba 自定义词典与 TF-IDF 提取关键词
- 支持离线训练领域模型并在运行时优先加载
- 将评论级分析结果回写数据库
- 在前端 `/nlp` 页面展示真实数据与进度条
- 补充 PM 联调指南与 worker 日志观察方式

### Out of Scope

- 不提供在线训练 API
- 不在前端开放“重训模型”按钮
- 不引入 WebSocket，前端使用轮询刷新
- 不在本阶段切换到其他机器学习模型

## Existing Context

- 当前 `backend/app/api/routes/nlp.py` 仅返回 mock 数据
- 当前 `frontend/src/views/NlpView.vue` 为静态页面，未接真实接口
- `reviews` 表已有 `nlp_polarity` 与 `nlp_score` 字段，但缺少完整任务状态与错误信息表达
- 项目当前 `docker-compose.yml` 仅包含 `mysql`、`backend`、`frontend`

## Architecture

系统拆分为四个清晰单元：

### 1. FastAPI API Layer

负责接收前端请求、校验任务是否可启动、查询电影级聚合进度，不直接执行耗时 NLP 逻辑。

### 2. Celery Worker Layer

独立于 FastAPI 运行，消费 Redis 队列中的 NLP 任务。每个任务以 `movie_id` 为粒度，分页读取该电影的评论并完成分析与回写。

### 3. NLP Engine Layer

纯 Python 服务层，内部继续分为：

- `BaseSentimentAnalyzer`：统一分析接口
- `SnowNLPSentimentAnalyzer`：具体 SnowNLP 实现
- `KeywordExtractor`：基于 Jieba 的关键词提取
- `BiasCorrectionPolicy`：电影领域误判纠偏策略

该层不依赖 Web 或 Celery，便于单元测试与后续替换分析器实现。

### 4. Offline Trainer Layer

通过 CLI 读取领域双极语料，训练并输出 SnowNLP 模型文件到固定目录。在线 worker 启动时只加载模型，不执行训练。

## Proposed File Structure

### Backend

- `backend/app/api/routes/nlp.py`
  - 真实 NLP 启动与进度查询接口
- `backend/app/schemas/nlp.py`
  - 请求与响应模型
- `backend/app/services/nlp_service.py`
  - API 到 Celery / DB 的协调逻辑
- `backend/app/services/nlp_progress_service.py`
  - 电影级统计与进度聚合
- `backend/app/workers/nlp/celery_app.py`
  - Celery app 配置
- `backend/app/workers/nlp/tasks.py`
  - Celery 任务定义
- `backend/app/workers/nlp/analyzers/base.py`
  - 策略接口
- `backend/app/workers/nlp/analyzers/snownlp_analyzer.py`
  - SnowNLP 分析器
- `backend/app/workers/nlp/keywords.py`
  - Jieba 关键词提取逻辑
- `backend/app/workers/nlp/bias_rules.py`
  - 电影语境纠偏规则
- `backend/app/workers/nlp/train_sentiment.py`
  - 离线训练 CLI
- `backend/app/workers/nlp/resources/movie_dict.txt`
  - 影视行业自定义词典
- `backend/app/workers/nlp/training_data/positive.txt`
  - 领域正向语料
- `backend/app/workers/nlp/training_data/negative.txt`
  - 领域负向语料
- `backend/runtime/nlp/snownlp/`
  - 训练产物输出目录
- `backend/tests/...`
  - API、worker、analyzer、训练回退相关测试

### Frontend

- `frontend/src/views/NlpView.vue`
  - 接真实接口的调度中心页面
- `frontend/src/services/nlp.js`
  - NLP 页面专用 API 封装
- `frontend/src/tests/nlp-view.spec.js`
  - 页面行为测试

### Docs

- `docs/superpowers/specs/2026-04-01-phase-03-nlp-design.md`
- `docs/PM_NLP_PHASE03_GUIDE.md`

## Data Model Changes

评论级状态需要明确表达分析进度与异常，建议在 `reviews` 表补齐以下字段：

- `nlp_status`
  - `PENDING | PROCESSING | DONE | FAILED`
- `nlp_keywords`
  - JSON 字符串或文本形式存储关键词列表
- `nlp_error_message`
  - 最近一次失败原因
- `nlp_analyzed_at`
  - 最近一次成功分析时间

保留并继续使用已有字段：

- `nlp_score`
- `nlp_polarity`

复用现有 `tasks` 表承载 NLP 任务元数据，沿用现有字段并补齐缺失字段：

- 继续使用：
  - `task_uuid`
  - `movie_id`
  - `task_type`
  - `status`
  - `message`
  - `created_at`
  - `updated_at`
- 约定：
  - `task_type = NLP_ANALYSIS`
  - `task_uuid` 同时作为 API 暴露的 `job_id`
  - `status = PENDING | STARTED | SUCCESS | FAILURE`
- 新增：
  - `queued_reviews`
  - `processed_reviews`
  - `failed_reviews`
  - `started_at`
  - `finished_at`

## Runtime Flow

### Trigger Flow

1. 前端点击某部电影的“启动分析”
2. FastAPI 校验该电影存在，且当前不存在同电影的进行中 NLP 任务
3. API 统计该电影可入列评论数
4. API 向 Celery 下发任务，仅传递 `movie_id` 与可选批处理参数
5. API 返回 `job_id`、`movie_id`、`queued_reviews`

### Worker Flow

1. Worker 根据任务参数分页读取该电影的评论：
   - 默认读取 `PENDING`
   - 当 `reprocess_failed = true` 时，额外纳入 `FAILED`
2. 读取时将当前批次状态更新为 `PROCESSING`
3. 对每条评论执行：
   - 文本清洗
   - Jieba 分词
   - TF-IDF Top-N 关键词提取
   - SnowNLP 情感打分
   - 偏差纠偏
   - 分数转标准化标签
4. 成功分析的评论更新为 `DONE`
5. 失败评论写入 `FAILED` 与错误信息
6. 任务结束后更新任务记录与电影级统计

### Frontend Refresh Flow

1. 页面初始化请求电影进度列表
2. 用户启动分析后保留当前 `job_id`
3. 页面每 3 至 5 秒轮询一次进度接口
4. 进度条、总览卡片、任务状态文本同步刷新

## Sentiment Analysis Design

### Analyzer Interface

`BaseSentimentAnalyzer` 的输入输出保持稳定：

- Input: 原始评论文本
- Output:
  - `score: float`
  - `polarity: POSITIVE | NEUTRAL | NEGATIVE`
  - `keywords: list[str]`
  - `corrections: list[str]`

### Jieba Dictionary Strategy

加载影视行业专属词典，保证词语如以下内容不会被错误切分：

- 演技
- 运镜
- 配乐
- 空降
- 剪辑
- 镜头语言
- 节奏感
- 后劲大

关键词提取采用 Jieba TF-IDF，先做停用词过滤，再提取 Top-N 高频词。

### SnowNLP Model Strategy

运行时初始化顺序：

1. 尝试从 `backend/runtime/nlp/snownlp/` 加载领域模型
2. 若加载成功，记录 info 日志并使用领域模型
3. 若模型缺失或加载失败，记录 warning 日志并回退到原生 `SnowNLP`

### Bias Correction Strategy

SnowNLP 对电影评论存在语料偏差，因此需要一层轻量规则纠偏。规则以“小幅修正分数或中和极端负向”为原则，不取代模型本体。

优先处理的纠偏词包括：

- 恐怖
- 血腥
- 压抑
- 阴间
- 窒息感
- 疯感
- 上头

纠偏规则命中时记录结构化日志：

- `review_id`
- `raw_score`
- `matched_terms`
- `adjusted_score`
- `final_polarity`

该日志用于满足 Phase 03 的“恐怖血腥被纠偏”联调证据要求。

### Label Mapping

- `score >= 0.65` -> `POSITIVE`
- `0.4 <= score < 0.65` -> `NEUTRAL`
- `score < 0.4` -> `NEGATIVE`

阈值保持配置化，便于后续按语料效果微调。

## Offline Training Design

### CLI Entry

训练通过 CLI 执行，例如：

```bash
python -m app.workers.nlp.train_sentiment
```

### Training Inputs

- `positive.txt`
- `negative.txt`

每行一条评论语料，要求 UTF-8 编码，去除空行与重复行。

### Training Outputs

训练产物输出到：

- `backend/runtime/nlp/snownlp/`

产物目录由运行时配置读取，不把二进制产物硬编码进源码路径。

### Failure Handling

- 训练语料缺失时 CLI 直接失败并返回明确错误
- 训练成功前不覆盖已有可用模型
- 新模型生成完成后再原子替换，避免 worker 加载半成品

## API Design

### POST `/api/v1/nlp/movies/{movie_id}/analyze`

用途：启动某部电影的 NLP 分析任务

Request:

- `batch_size: int | None`
- `reprocess_failed: bool = false`

Response:

- `job_id`
- `movie_id`
- `status`
- `queued_reviews`
- `message`

约束：

- 同一部电影同一时刻只允许一个运行中的 NLP 任务
- 当可分析评论数为 0 时，返回明确提示，不创建任务

### GET `/api/v1/nlp/movies/progress`

用途：返回按电影聚合的分析进度列表

每部电影返回：

- `movie_id`
- `title`
- `total_reviews`
- `done_reviews`
- `processing_reviews`
- `pending_reviews`
- `failed_reviews`
- `progress_percent`
- `current_job_status`
- `last_analyzed_at`

### GET `/api/v1/nlp/jobs/{job_id}`

用途：返回单个 Celery 任务的状态明细，用于联调与调试

返回：

- `job_id`
- `movie_id`
- `status`
- `queued_reviews`
- `processed_reviews`
- `failed_reviews`
- `started_at`
- `finished_at`
- `error_message`

## Frontend Design

`/nlp` 页面从静态展示改为真实任务看板，保留现有视觉方向，调整为以下区域：

### Top Summary

- 全站待分析评论数
- 全站已分析评论数
- Worker 状态

### Movie Progress List

每部电影一行，展示：

- 电影标题
- 总评论数
- 已分析 / 处理中 / 待分析 / 失败数
- 进度条
- 当前任务状态
- “启动分析”按钮

### Refresh Behavior

- 页面首次进入立即加载
- 启动分析成功后立即刷新
- 轮询刷新间隔 3 至 5 秒
- 组件销毁时停止轮询，避免内存泄漏

## Infrastructure Changes

### Docker Compose

新增：

- `redis`
- `celery-worker` 服务

依赖关系：

- `backend` 依赖 `mysql`
- `celery-worker` 依赖 `mysql` 与 `redis`

### Backend Dependencies

新增依赖：

- `celery`
- `redis`
- `jieba`
- `snownlp`

如 SnowNLP 训练需要额外运行依赖，在 requirements 中明确声明。

## Error Handling

### API Layer

- 电影不存在 -> 404
- 任务重复启动 -> 409
- 无可分析评论 -> 400

### Worker Layer

- 单条评论异常不终止整批任务
- 批次处理异常需要记录任务失败原因
- 模型加载失败自动回退，不阻断主流程

### Frontend Layer

- 启动任务失败时展示明确错误提示
- 轮询失败时展示非阻塞告警，并允许手动刷新

## Testing Strategy

### Backend Unit Tests

- 自定义词典是否参与分词
- TF-IDF 关键词提取结构是否正确
- 情感分数到标签映射是否正确
- 纠偏词命中后分数与标签是否被修正
- 领域模型缺失时是否回退到原生 SnowNLP

### Worker Tests

- 仅处理指定电影评论
- 成功评论正确写回
- 异常评论标记为 `FAILED`
- 任务统计字段正确更新

### API Tests

- 启动分析接口成功入列
- 重复任务被拦截
- 进度聚合接口返回正确计数

### Frontend Tests

- 页面加载请求真实进度接口
- 点击启动按钮触发分析请求
- 轮询刷新后页面状态更新

## PM Integration Guide Expectations

联调说明需至少覆盖：

1. 如何启动 `mysql`、`redis`、`backend`、`frontend`
2. 如何启动 Celery worker
3. 如何执行离线训练命令
4. 如何进入 `/nlp` 页面并触发分析
5. 如何观察 worker 日志中的纠偏证据

## Acceptance Criteria

- Redis 与 Celery 在本地环境可正常运行
- 可以通过 API 启动某部电影的分析任务
- Worker 能独立消费任务并回写评论分析结果
- `/nlp` 页面展示真实电影级进度
- 离线训练入口可生成领域模型
- 模型缺失时系统仍可通过回退策略完成分析
- 日志中能看到“恐怖/血腥”等词触发纠偏的记录
- 提供 PM 联调说明

## Risks And Mitigations

### Risk: 训练语料不足导致模型提升有限

Mitigation:

- 保留回退模式
- 保留纠偏词典
- 将阈值配置化

### Risk: 同电影重复入列导致状态覆盖

Mitigation:

- API 层拦截
- 任务表状态双重校验

### Risk: Celery / Redis 本地环境不稳定

Mitigation:

- 在 Docker Compose 中显式配置 Redis
- 提供最小联调命令与日志排障指南

## Implementation Direction

后续实现阶段按以下顺序推进：

1. 基础设施与依赖
2. 训练与分析器骨架
3. Worker 任务与数据库状态流转
4. FastAPI 接口
5. 前端 `/nlp` 页面接线
6. 测试与联调文档
