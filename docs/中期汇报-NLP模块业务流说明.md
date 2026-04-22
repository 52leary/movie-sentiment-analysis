# 中期汇报支撑文档：NLP 模块业务流说明

> 结论先行：当前项目的 NLP 模块已经不是“单一情感分析器”，而是一条完整的电影级异步分析流水线。
>
> 实际代码表现为：
>
> 1. 按电影发起任务，而不是全局一次性分析。
> 2. 优先使用 Transformer 做主分析。
> 3. SnowNLP 既是辅助评分器，也是故障降级方案。
> 4. 最终结果统一收束成二元极性：`POSITIVE` / `NEGATIVE`。
> 5. 结果不仅写回情感极性，还会写回置信度、规则命中、关键词、模型版本，并进一步支撑可视化报告。

## 1. 代码依据

NLP 模块的真实实现主要分布在以下文件中：

| 文件 | 作用 |
| --- | --- |
| `backend/app/api/routes/nlp.py` | NLP 任务触发、进度查询、结果查询、取消任务、后端状态查询 |
| `backend/app/services/nlp_service.py` | 任务入队、并发冲突控制、Celery/本地线程分发、任务取消 |
| `backend/app/services/nlp_progress_service.py` | 电影级进度概览、Worker 状态、任务详情 |
| `backend/app/services/nlp_results_service.py` | 结果聚合、词云、代表性评论、加权评分输出 |
| `backend/app/services/sentiment_weighting.py` | 评论基础分、帮助度综合分、电影总综合分的权重公式 |
| `backend/app/workers/nlp/tasks.py` | 真实的批处理主流程，负责逐条分析并写回数据库 |
| `backend/app/workers/nlp/analyzers/transformer_analyzer.py` | Transformer 主分析器 |
| `backend/app/workers/nlp/analyzers/snownlp_analyzer.py` | SnowNLP 辅助分析器 |
| `backend/app/workers/nlp/calibration.py` | 二元收束与业务校准层 |
| `backend/app/workers/nlp/text_normalizer.py` | 文本标准化 |
| `backend/app/workers/nlp/keywords.py` | Jieba 关键词抽取 |
| `backend/app/workers/nlp/bias_rules.py` | 雪崩词、恐怖片语境等偏置修正 |
| `frontend/src/views/NlpView.vue` | 管理员端 NLP 调度中心 |
| `frontend/src/components/nlp/NlpResultsDrawer.vue` | 结果抽屉，支持筛选、排序、分页、明细查看 |

## 2. 模块技术栈

### 2.1 后端与任务调度

- FastAPI：提供电影级 NLP 调度接口。
- SQLAlchemy Async + MySQL：保存评论分析状态与结果。
- Celery + Redis：存在标准异步队列实现。
- 本地线程回退：如果没有可用 Celery Worker，系统会自动退回到本地线程执行。

### 2.2 模型与文本处理

- Hugging Face Transformers + Torch：主情感模型运行框架。
- 当前默认模型：`wen-666/bert-tiny-chinese-sentiment`
- SnowNLP：辅助评分器，同时也是主模型异常时的容灾降级方案。
- Jieba：关键词抽取与电影领域词典加载。
- 自定义校准规则：对反转语气、强烈词、星级信息、低置信度场景进行二元校准。

### 2.3 前端展示

- Vue 3 + Element Plus：调度面板、任务卡片、结果抽屉。
- 5 秒轮询：任务运行期间，前端持续刷新电影分析进度。

## 3. NLP 模块的真实业务流

## 3.1 页面入口与任务触发

管理员在 `NlpView.vue` 中对某一部电影点击“启动分析”后，前端会调用：

- `POST /api/v1/nlp/movies/{movie_id}/analyze`

请求体包括：

- `batch_size`
- `reprocess_failed`

当前页面默认发的是：

- `batch_size=100`
- `reprocess_failed=false`

这说明当前系统的分析粒度是“按电影逐部分析”，而不是“全站一次性分析”。

## 3.2 任务入队与并发控制

`NLPService.enqueue_movie_job()` 的流程如下：

1. 检查电影是否存在。
2. 回收超时未推进的旧任务 `recover_stale_nlp_jobs()`。
3. 检查该电影是否已经有 `PENDING/STARTED` 的分析任务。
4. 统计本次真正可分析的评论数量：
   - `nlp_status is NULL`
   - 或 `PENDING`
   - 如果允许重试失败评论，还会额外纳入 `FAILED`
5. 创建一条 `task_type="NLP_ANALYSIS"` 的任务记录。
6. 调用 `_dispatch_movie_job()` 分发任务。

这一步的核心目标是：同一部电影同一时间只允许存在一个正在跑的 NLP 任务。

## 3.3 Celery 与本地回退的双调度实现

`_dispatch_movie_job()` 会先判断当前环境里有没有可用的 NLP Worker：

1. 优先用 `celery_app.control.inspect()` 检查 `nlp` 队列是否在线。
2. 如果有可用 Worker，就走：
   - `process_movie_reviews_task.delay(...)`
3. 如果没有 Worker，或者分发失败，就直接退回到：
   - `launch_local_movie_reviews_task(...)`

因此，当前系统的真实行为是：

- 生产/完整容器环境下可以走 `Celery + Redis`
- 开发或演示环境下即使没有 Celery Worker，也能本地线程直接跑通

这也是项目比较适合中期演示的一个原因。

## 3.4 Worker 侧的主处理流程

真实处理逻辑写在 `process_movie_reviews()` 中。

它的步骤是：

1. 抢占任务，把任务从 `PENDING` 改成 `STARTED`。
2. 将任务消息改成 `loading analyzer`。
3. 加载主分析器和辅助分析器。
4. 按 `batch_size` 从数据库中分批取出未分析评论。
5. 对每一条评论：
   - 先把 `review.nlp_status` 改成 `PROCESSING`
   - 做文本标准化
   - 运行主分析器
   - 运行 SnowNLP 辅助分析器
   - 做业务规则校准
   - 计算融合基础分
   - 提取关键词
   - 写回 `reviews` 表
6. 每处理完一条评论，就更新任务的 `processed_reviews` 和 `failed_reviews`。
7. 全部完成后，把任务状态改成 `SUCCESS`。

因此，该模块的处理粒度是“任务按批取数，但结果按评论逐条写回”。

## 3.5 文本预处理

当前代码中的文本清洗比较轻，但很明确：

- `normalize_review_text()` 会把多余空白压缩成一个空格
- 连续多个感叹号、问号、波浪号会被统一规整

所以它不是复杂的分词清洗链，而是一个轻量标准化入口，主要为了减少异常标点对模型推断的干扰。

## 3.6 主分析器：Transformer

Transformer 主分析器由 `build_primary_analyzer()` 创建，当前默认配置来自 `core/config.py`：

- `NLP_ANALYZER_BACKEND=transformer`
- `NLP_TRANSFORMER_MODEL_NAME=wen-666/bert-tiny-chinese-sentiment`
- `NLP_TRANSFORMER_MODEL_VERSION=transformer:v3-zh-binary-tiny`
- `NLP_TRANSFORMER_LOCAL_FILES_ONLY=true`

真实实现上还有几层防护：

### 3.6.1 模型缓存目录

模型缓存目录是：

- `/app/runtime/nlp/huggingface`

代码会先确保该目录存在。

### 3.6.2 初始化超时保护

`TransformerSentimentAnalyzer` 在初始化模型时不是直接阻塞主线程，而是：

- 用单独线程初始化 pipeline
- 用 `init_timeout_seconds` 控制超时

如果初始化超时或失败，就直接进入 SnowNLP 回退逻辑。

### 3.6.3 推理超时保护

每条文本推理都通过 `ThreadPoolExecutor` 执行，并设置 `inference_timeout_seconds`。

一旦超时：

- 分析器会标记为不健康 `_healthy=False`
- 后续就不再继续使用该实例

### 3.6.4 标签映射

分析器内部是兼容三分类标签的，但当前运行配置已经把标签映射成了二元结果：

- `LABEL_0 -> NEGATIVE`
- `LABEL_1 -> POSITIVE`

所以虽然代码保留了兼容 `NEUTRAL` 的能力，但当前默认模型是二分类。

## 3.7 辅助分析器：SnowNLP

SnowNLP 在当前系统里承担两个角色：

1. 辅助评分器
2. 主模型失效时的降级兜底器

`SnowNLPSentimentAnalyzer` 的真实实现包含：

- 自定义模型文件加载：如果本地 `sentiment.marshal` 存在就优先使用
- Jieba 领域词典加载：`resources/movie_dict.txt`
- 偏置修正：针对“恐怖、血腥、压抑”等电影语境词进行分值补偿
- 关键词抽取：返回 `keywords`

需要注意：

- SnowNLP 自身还能映射出 `POSITIVE/NEUTRAL/NEGATIVE`
- 但在主流程里，它主要被用来提供辅助分值 `assistant_result.score`
- 最终入库的极性仍然由后续的融合分决定

## 3.8 二元收束与业务校准层

`calibration.py` 是这个模块最值得讲的实现之一。

它的作用不是再跑一次模型，而是把模型概率做业务语境校准，并最终统一成二元极性。

### 3.8.1 中性塌缩

如果上游输出里还有 `NEUTRAL` 概率，代码会先把中性概率均分到正负两端，再进入后续判断。

### 3.8.2 规则校准内容

当前已实现的校准维度包括：

- 否定表达
  - 如“不喜欢”“不好看”“看不下去”“浪费时间”
- 转折表达
  - 如“但是”“不过”“可惜”“却”
- 电影语境组合
  - 例如“恐怖 + 到位”“血腥 + 过头”
- 强烈正负向词
  - 如“封神”“神作”“年度最佳”
  - 如“烂片”“难看”“年度最烂”
- 星级参考
  - 1 星、2 星、4 星、5 星都会对分值做明显拨动
  - 3 星会做轻微中和
- 低置信度保护
  - 在模型不够确定时，尽量避免极端误判

### 3.8.3 校准输出

校准层最终输出：

- `final_label`
- `final_score`
- `confidence`
- `rule_hits`
- `adjusted_probs`

其中 `rule_hits` 会原样写回数据库，方便在中期汇报中说明“系统不是黑盒”。

## 3.9 融合基础分的计算

评论最终写入数据库的 `nlp_score` 并不是直接等于 Transformer 分数。

真实计算来自 `compute_review_base_score()`，它会综合：

1. Transformer 校准后的分数
2. SnowNLP 辅助分数
3. 用户原始星级映射分
4. Transformer 置信度
5. 多信号是否一致
6. 多信号是否冲突

其思路可以概括为：

- 主模型置信度高时，更相信 Transformer
- 主模型置信度低时，提高星级参考权重
- 如果 Transformer、SnowNLP、星级方向一致，则给予一致性加成
- 如果方向冲突，则施加冲突惩罚

当前公式版本号写死为：

- `transformer-snownlp-stars-helpfulness-v4`

这也是报告模块后续能展示“总综合分数”的基础。

## 3.10 关键词提取

关键词提取由 `KeywordExtractor` 完成：

- 基于 `jieba.analyse.extract_tags`
- 加载电影领域用户词典 `movie_dict.txt`
- 默认取前 8 个关键词

关键词最终会以 JSON 字符串形式写入：

- `review.nlp_keywords`

后续报告模块里的词云，完全依赖这个字段聚合生成。

## 3.11 降级与失败处理

当前代码在异常处理上做了双层兜底：

### 3.11.1 Transformer 级别兜底

如果主分析器在某条评论上报错，而当前请求后端是 `transformer`，系统会立即：

1. 构造 `_SnowNlpRawAdapter`
2. 重新跑一遍该条评论
3. 用 SnowNLP 路径继续完成校准、融合、关键词提取

### 3.11.2 评论级失败

如果连回退也失败，则：

- `review.nlp_status="FAILED"`
- `review.nlp_error_message=str(exc)`

也就是说，系统允许单条评论失败，但不会因为单条失败而直接让整部电影的任务崩掉。

## 3.12 任务进度、取消与超时恢复

### 3.12.1 进度

`nlp_progress_service.py` 会聚合每部电影的：

- `total_reviews`
- `done_reviews`
- `processing_reviews`
- `pending_reviews`
- `failed_reviews`
- `active_task`
- `last_analyzed_at`

前端每 5 秒拉一次 `/api/v1/nlp/movies/progress`。

### 3.12.2 取消

前端点击“取消分析”后，会调用：

- `POST /api/v1/nlp/jobs/{job_id}/cancel`

后端把任务状态标成 `CANCELLED`。Worker 在处理每一条评论前都会刷新任务状态，所以能在批处理中及时停下来。

### 3.12.3 超时恢复

`recover_stale_nlp_jobs()` 会回收长时间没有推进的任务：

- 把任务标记成 `FAILURE`
- 把已经卡在 `PROCESSING` 的评论重置回 `PENDING`

这保证了下次还能重新分析，不会把数据永远锁死在处理中状态。

## 4. NLP 结果如何流转到后续模块

### 4.1 评论级结果写回

每条评论会写回以下关键字段：

- `nlp_status`
- `nlp_polarity`
- `nlp_score`
- `nlp_confidence`
- `nlp_model_version`
- `nlp_rule_hits`
- `nlp_keywords`
- `nlp_error_message`
- `nlp_analyzed_at`

### 4.2 报告级聚合

`NLPResultsService.get_movie_results()` 会基于所有 `DONE` 评论继续聚合出：

- 情感分布
- 关键词统计
- 词云数据
- 帮助度加权分
- 代表性正向评论
- 代表性负向评论
- 电影总综合分数

所以 NLP 模块不是“分析完就结束”，而是报告模块的数据源头。

## 5. 与需求文档冲突时，应以代码为准的点

### 5.1 当前接口是“按电影分析”，不是“全局统一分析”

早期 API 文档里写的是：

- `GET /api/v1/nlp/jobs`
- `POST /api/v1/nlp/analyze`

但实际代码已经变成：

- `POST /api/v1/nlp/movies/{movie_id}/analyze`
- `GET /api/v1/nlp/movies/progress`
- `GET /api/v1/nlp/movies/{movie_id}/results`

这意味着项目已经从“全局批处理”升级成了“电影级调度”。

### 5.2 实际运行不是只依赖 Celery

文档更强调 `Celery + Redis`，但真实代码为了保证演示可跑通，加入了本地线程回退机制。

也就是说：

- 有 Worker 时走 Celery
- 没 Worker 时照样能跑

### 5.3 当前最终结果是二元极性，不再输出中立类

虽然部分旧文档和旧设计还提过 `NEUTRAL`，但当前主流程里：

- 最终 `review.nlp_polarity` 实际写入的是 `POSITIVE` 或 `NEGATIVE`
- `calibration.py` 也明确把中性概率塌缩进二元体系

### 5.4 当前代码没有真正加载停用词表

需求文档里提过“剔除停用词”，但当前实际代码里：

- 有领域词典加载
- 有关键词抽取
- 但没有显式加载停用词文件

所以中期汇报时应表述为：

- “当前已实现领域词典增强和关键词抽取”
- 不建议说“已完成停用词体系”

### 5.5 分析器预热线程存在，但没有接到应用启动流程

`prewarm_primary_analyzer_async()` 已经写好，但当前 `main.py` 没有主动调用它。

所以目前的真实行为是：

- 第一次分析任务启动时才加载主模型

## 6. 中期汇报时建议强调的实现亮点

1. NLP 模块不是单模型硬判，而是“Transformer 主路 + SnowNLP 辅路 + 规则校准 + 星级融合”的混合方案。
2. 结果不是只输出情感标签，还能解释“为什么这么判”，因为有 `rule_hits`、`model_version`、`confidence`。
3. 任务调度是按电影维度做的，便于管理、便于演示、也便于报告页面逐部查看。
4. 模块具备较强容错性：支持 Celery、本地回退、单条评论失败隔离、超时恢复。
