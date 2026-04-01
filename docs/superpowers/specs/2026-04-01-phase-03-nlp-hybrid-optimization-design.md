# Phase 03 NLP Hybrid Optimization Design

## Goal

在保留当前 `FastAPI + Celery + Redis + Jieba + Vue` 基础设施的前提下，将 Phase 3 的评论情感分析从 `SnowNLP 主判别` 升级为 `Transformer 主判别 + 规则校准 + 星级弱监督 + Jieba 关键词抽取解耦` 的 Hybrid 方案，重点解决以下问题：

- 明显消极评论被误判为 `NEUTRAL`
- 明显积极评论大量落入 `NEUTRAL`
- 否定句、转折句、短评、电影领域语境词识别不稳定
- `/nlp` 结果查看页缺少按 `POSITIVE / NEUTRAL / NEGATIVE` 的筛选能力

## Confirmed Constraints

- 当前机器内存接近上限，不适合常驻重型模型服务
- 用户接受 `仅在分析时单独启动 NLP Worker`
- 本阶段仍然以本地 Docker / 本地开发联调为主要运行场景
- 需要贴合现有 Phase 3 代码结构，优先做可演进改造，而不是推倒重来

## Root Cause Summary

当前实现的问题不是单一阈值不合理，而是情感分析链路能力不足：

1. `SnowNLP` 对中文短评、否定句、口语句理解能力有限
2. 当前规则层只有少量“命中词后统一加分”的纠偏，无法处理常见负向模式
3. 已有 `rating_stars` 没有进入情感判别链路
4. 关键词抽取和情感判别耦合度过高，容易出现“抽到正向词但整句是否定”的误导
5. 训练语料非常少，无法支撑领域微调带来稳定收益

因此，继续在当前 `SnowNLP + 少量规则` 上小修小补，只能缓解个别案例，无法从根上提升准确率。

## Proposed Direction

采用 `Hybrid` 方案：

- `Transformer` 作为核心情感分类器
- `规则校准层` 处理否定、转折、电影语境等高频误判模式
- `rating_stars` 作为弱监督信号做轻量修正
- `Jieba` 继续承担关键词抽取，但与情感判别解耦
- `SnowNLP` 降级为兜底方案或调试对照方案，不再作为主判别器

这是当前项目在效果、工程复杂度和机器承载能力之间最平衡的路径。

## Architecture

### 1. Worker Orchestration Layer

沿用当前 Celery 任务模型，继续按电影维度批量分析评论。FastAPI 仍然负责：

- 启动任务
- 查询电影进度
- 查询评论分析结果

Worker 只在分析时启动，不常驻占用较高内存。

### 2. Sentiment Inference Layer

新增独立的 Transformer 情感分类器组件，输入评论文本，输出：

- `positive_prob`
- `neutral_prob`
- `negative_prob`
- `raw_polarity`
- `raw_confidence`

这一层只负责“理解文本情绪”，不直接处理关键词提取，也不直接读取星级。

### 3. Sentiment Calibration Layer

在模型输出之后追加校准逻辑，综合：

- 否定模式
- 转折模式
- 电影领域语境词
- 星级弱监督

输出最终：

- `nlp_polarity`
- `nlp_score`
- `nlp_confidence`
- `nlp_rule_hits`

### 4. Keyword Extraction Layer

保留 `Jieba + 自定义电影词典`，仅用于抽取关键词，不再参与情感极性计算。

### 5. Results Filtering Layer

扩展结果查询接口，支持后端按情绪和状态过滤，前端抽屉页直接请求筛选后的结果集，而不是拉全量结果后本地过滤。

## Business Flow

每条评论在 Worker 内部的处理流程如下：

### Step 1: Load Review Context

读取：

- `review.content`
- `review.rating_stars`
- `review.id`
- `movie_id`

### Step 2: Text Normalization

执行轻量清洗：

- 去掉多余空白和无意义重复符号
- 保留否定词：`不 / 没 / 无 / 别 / 并不 / 不是`
- 保留转折词：`但是 / 不过 / 可惜 / 却`
- 保留电影语境词：`恐怖 / 血腥 / 压抑 / 上头 / 疯感`

输出 `normalized_text`。

### Step 3: Transformer Raw Inference

Transformer 先给出原始情感判断：

- `raw_label`
- `raw_confidence`
- `raw_probs`

示例：

- `POSITIVE 0.84`
- `NEGATIVE 0.91`
- `NEUTRAL 0.52`

### Step 4: Rule-Based Calibration

根据文本模式进行校准：

#### 4.1 Negation Calibration

识别高频否定模式：

- `不喜欢`
- `不好看`
- `没感觉`
- `不推荐`
- `不太行`
- `有问题`
- `看不下去`

规则目标：

- 防止包含“喜欢 / 好看 / 感觉”等字面正向词时被误判为中性或积极
- 对连续负向短语增加负向权重

#### 4.2 Contrast Calibration

识别转折句：

- `前面还行，但是后面崩了`
- `演员不错，不过剧情太差`

规则目标：

- 提高转折后半句的权重
- 避免被前半句较弱正向表达稀释成中性

#### 4.3 Movie Context Calibration

识别电影评论里的特殊语境：

- 词本身中性或偏负，但在语境里可能是夸奖：`恐怖 / 血腥 / 压抑 / 阴间 / 疯感 / 上头`
- 搭配赞赏词时应偏积极：`到位 / 拉满 / 带劲 / 绝了 / 有感觉`
- 搭配排斥词时应偏负向：`过头 / 劝退 / 不适 / 难受 / 生理不适`

规则目标：

- 不把“恐怖血腥”机械当成负向
- 让电影语境词与上下文共现模式一起决定方向

### Step 5: Rating Weak Supervision

星级不是主标签来源，只做轻量修正：

- `1-2 星`：轻微增强负向概率
- `4-5 星`：轻微增强正向概率
- `3 星`：通常不修正

规则目标：

- 对文本本身较短、模型置信度较低的评论提供辅助信号
- 避免“文本强负向但模型犹豫时落中性”的情况

### Step 6: Final Standardization

将校准结果标准化落库：

- `nlp_status`
- `nlp_polarity`
- `nlp_score`
- `nlp_confidence`
- `nlp_keywords`
- `nlp_model_version`
- `nlp_rule_hits`
- `nlp_analyzed_at`

### Step 7: Frontend Query And Filtering

前端在查看电影结果时请求：

- 情绪过滤：`POSITIVE / NEUTRAL / NEGATIVE`
- 状态过滤：`DONE / FAILED / PROCESSING`
- 分页或条数限制：`limit`

后端直接按条件查询，前端只负责展示，不承担业务筛选逻辑。

## Example Cases

### Case 1: `剧本有问题。`

当前实现常见结果：

- `score = 0.5`
- `polarity = NEUTRAL`

Hybrid 方案：

1. Transformer 会先感知该句偏负向
2. 规则层命中 `问题类负向短评`
3. 无需依赖星级也应输出负向

预期结果：

- `final_polarity = NEGATIVE`
- `nlp_score` 落在低分区间，例如 `0.18 ~ 0.30`

### Case 2: `真的不喜欢，不好看，没感觉`

当前实现常见结果：

- 抽到关键词：`好看 / 喜欢 / 感觉 / 真的`
- `score = 0.54466`
- `polarity = NEUTRAL`

Hybrid 方案：

1. Transformer 识别连续否定情绪
2. 规则层命中 `不喜欢 / 不好看 / 没感觉`
3. 三组否定模式叠加，最终稳定落负向

预期结果：

- `final_polarity = NEGATIVE`
- `nlp_score` 落在明显负向区间，例如 `0.05 ~ 0.18`

### Case 3: `真的很好看，后劲很大，演员演技在线`

当前实现通常能判正向，但稳定性取决于样本分布。

Hybrid 方案：

1. Transformer 输出高正向概率
2. `很好看 / 后劲很大 / 演技在线` 均为稳定正向信号
3. 若存在 `4-5 星`，再轻微增强正向置信度

预期结果：

- `final_polarity = POSITIVE`
- `nlp_score` 落在高分区间，例如 `0.85 ~ 0.97`

### Case 4: `烂片，浪费时间`

当前实现常见结果：

- `score = 0.52`
- `polarity = NEUTRAL`

Hybrid 方案：

1. Transformer 识别强烈负向
2. 规则层命中 `强负向短评词`
3. 若星级为 `1-2 星`，再轻微增强负向置信度

预期结果：

- `final_polarity = NEGATIVE`
- `nlp_score` 落在极低区间，例如 `0.02 ~ 0.12`

### Case 5: `恐怖又血腥，氛围太到位了`

当前实现依赖“命中词统一加分”，纠偏能力比较粗糙。

Hybrid 方案：

1. Transformer 识别整体是赞赏语气
2. 规则层识别 `恐怖 / 血腥` 属于电影语境词
3. `氛围到位` 属于赞赏表达，整体输出正向

预期结果：

- `final_polarity = POSITIVE`
- `nlp_score` 落在较高区间，例如 `0.72 ~ 0.90`

### Case 6: `前半段还行，但是后面完全崩了`

Hybrid 方案：

1. Transformer 感知整体偏负向
2. 规则层命中转折结构
3. 提高 `但是后面完全崩了` 的权重

预期结果：

- `final_polarity = NEGATIVE`

## Data Model Changes

建议在现有 `reviews` 表基础上新增：

- `nlp_confidence`
- `nlp_model_version`
- `nlp_rule_hits`

说明：

- `nlp_confidence` 用于人工排查低置信误判样本
- `nlp_model_version` 用于后续对比不同模型版本效果
- `nlp_rule_hits` 记录命中的校准规则，便于联调和分析

## API Changes

### Existing Endpoint To Extend

当前结果接口：

- `GET /api/v1/nlp/movies/{movie_id}/results?limit=50`

建议扩展为：

- `GET /api/v1/nlp/movies/{movie_id}/results?limit=50&polarity=NEGATIVE&status=DONE`

建议支持的查询参数：

- `polarity`: `POSITIVE | NEUTRAL | NEGATIVE`
- `status`: `DONE | FAILED | PROCESSING | PENDING`
- `limit`

必要时可继续扩展：

- `confidence_lte`
- `keyword`

## Frontend Changes

在当前结果抽屉中新增：

- 情绪过滤：`全部 / 正向 / 中性 / 消极`
- 状态过滤：`全部 / 已完成 / 失败 / 处理中`
- 可选低置信度过滤：`只看低置信样本`

交互原则：

- 切换筛选项时直接重新请求后端
- 不在前端持有全量评论做复杂筛选
- 筛选条件应与 URL 请求参数一一对应

## Runtime And Resource Strategy

为适应当前机器资源情况，采用以下约束：

- NLP Worker 不常驻
- 分析时单独启动 NLP Worker
- Worker 并发数控制为 `1`
- 推理采用小批次处理，例如 `16 ~ 32` 条评论一批
- 主系统仍维持当前 `mysql + redis + backend + frontend`

该策略的重点是：把较重的模型内存占用限制在“分析时、单 Worker、可控批量”范围内，避免常驻过载。

## Suggested Implementation Order

1. 新增 Hybrid 优化设计文档与实现计划
2. 在后端引入新的情感分类器抽象
3. 接入 Transformer 主分类器
4. 补充规则校准层
5. 扩展评论结果字段与结果查询过滤参数
6. 改造前端结果抽屉的筛选能力
7. 补充针对关键误判样例的测试

## Acceptance Criteria

- 明显负向短评不再大面积落入 `NEUTRAL`
- 明显正向短评不再大面积落入 `NEUTRAL`
- 否定句和转折句判别明显优于当前实现
- 电影语境词不再被机械误判
- `/nlp` 查看分析结果支持按 `POSITIVE / NEUTRAL / NEGATIVE` 过滤
- Worker 只在分析时启动，当前机器运行可承受

## Recommendation

本次优化不建议继续以 `SnowNLP` 为中心修补，而应正式将 Phase 3 的情感分析升级为：

- `Transformer 主分类`
- `规则校准`
- `星级弱监督`
- `关键词抽取解耦`
- `结果页后端筛选`

这条路径既能正面解决你当前看到的误判问题，也能与现有项目结构自然衔接，是 Phase 3 后续优化的推荐实施方向。
