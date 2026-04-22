# Phase 05 Roadmap：评论有用数、实时进度、加权评分与词云治理

## 1. 本轮目标
本轮不是推翻现有 Phase 02~04 的实现，而是在当前代码基线上做一次“二次架构升级”，集中解决以下真实缺口：

1. 爬虫未采集评论“有用”信息，导致评论明细、情感评分、代表评论和报表都缺少重要权重信号。
2. 新建/追加爬取任务后，用户在结果真正出现前几乎感知不到进度，当前只有零散文本消息，没有稳定的实时进度反馈闭环。
3. 情感分析与报表仍然只基于 `nlp_score` 原始结果，没有把“有用数”纳入权重口径，导致高价值评论与普通评论被等权处理。
4. 词云缺少停用词治理，出现“不了”“不是”“有点”等低信息量词。
5. 评论时间当前只保留日期，丢失时分秒，导致“评论时间”和真实豆瓣时间对不上。

---

## 2. 现状判断
结合当前仓库实现，已确认以下事实：

1. `backend/app/models/review.py` 只有 `publish_time: Date`，没有 `useful_count`，也没有原始时间文本或完整时间戳。
2. `backend/app/workers/crawler/engine.py` 虽然会抓 `.comment-time` 的 `title`，但后续 `_normalize_publish_date()` 只保留 `YYYY-MM-DD`，时分秒在清洗阶段被丢弃。
3. `backend/app/api/routes/spider.py` 和 `backend/app/services/spider_service.py` 已经有任务状态接口和 SSE 事件流，说明“实时进度能力”不是从零开始，而是需要补齐进度口径、轮询兜底和前端可视化。
4. `frontend/src/views/MoviesView.vue` 目前只把 SSE 文本拼成一句状态消息，没有稳定进度条，也没有页面刷新后的任务恢复能力。
5. `backend/app/services/nlp_results_service.py` 当前词云直接基于 `nlp_keywords` 聚合，没有停用词二次过滤。
6. 报表代表评论当前只看极性与评分，没有把“有用数”纳入排序与展示。

---

## 3. 分阶段建议

### Phase 05A：评论元数据补齐与时间修复
目标：
- 为评论补齐 `useful_count`
- 保留兼容字段的同时引入完整发布时间
- 打通爬虫 -> 存储 -> API -> 评论抽屉展示

建议产物：
- `reviews` 表新增 `useful_count`
- 新增完整时间字段，例如 `publish_datetime` 或等价命名
- 新增原始时间文本字段，例如 `publish_time_raw`
- `/api/v1/movies/{id}/reviews` 返回有用数与完整时间
- 评论抽屉显示“有用 x”与完整评论时间

优先级：
- 最高

原因：
- 这是后续加权评分和代表评论排序的前置数据基础。

---

### Phase 05B：爬虫实时进度可视化闭环
目标：
- 基于现有 SSE 能力补齐可恢复、可轮询、可展示的任务进度条
- 让用户在页面刷新、切换页面、等待爬取时都能看到稳定进度

建议产物：
- 任务状态接口返回 `progress_percent`、`target_count`、`inserted_count`、`failed_count`、`phase`
- SSE 继续保留，前端增加轮询兜底
- Movies 页新增进行中任务卡片/电影卡进度条/抽屉顶部进度条
- 页面刷新后可恢复最近活跃任务

优先级：
- 高

原因：
- 当前已有底层事件流，实现成本可控，收益直接体现在用户体验。

---

### Phase 05C：有用数加权的情感评分与报表口径升级
目标：
- 不破坏 `nlp_score` 原始语义的前提下，引入“有用数加权”的业务评分口径
- 在 NLP 页面和报表页面体现高价值评论的权重

建议产物：
- 保留 `nlp_score` 作为原始模型输出
- 新增派生指标，例如 `sentiment_weight` / `weighted_sentiment_score`
- 报表综合评分改为帮助度加权聚合
- 正向/负向代表评论排序纳入 `useful_count`
- 结果接口和报表接口返回 `useful_count`

优先级：
- 中高

原因：
- 这是用户提出的“在情感分析和数据化模块中参考该数据进行评分”的核心实现。

---

### Phase 05D：词云降噪、关键词回填与阶段验收
目标：
- 为词云增加停用词与低信息词过滤
- 对已分析历史数据提供回填/重算能力
- 收尾做回归验证

建议产物：
- 停用词表文件
- 关键词抽取时的二次过滤
- 历史评论关键词回填命令或脚本
- 词云回归测试与联调手册

优先级：
- 中

原因：
- 依赖 NLP 结果链路，但和爬虫链路耦合较低，适合放在收尾治理阶段。

---

## 4. 推荐执行顺序
推荐顺序：

1. `phase-05A-review-metadata-time.md`
2. `phase-05B-spider-progress-ux.md`
3. `phase-05C-useful-weighted-sentiment.md`
4. `phase-05D-wordcloud-stopwords.md`

可并行说明：

1. Phase 05A 与 Phase 05B 可由不同开发者并行推进，但前提是不要同时改同一批 `movies/spider` 路由返回结构。
2. Phase 05C 依赖 Phase 05A 落库的 `useful_count` 字段，不建议先做。
3. Phase 05D 可以在 Phase 05C 后独立推进，也可以在后端关键词链路冻结后并行推进。

---

## 5. 架构口径建议

1. 不建议直接把 `publish_time` 从 `Date` 改名或硬替换，优先做兼容升级：保留原 `publish_time` 作为日期字段，再新增完整时间字段，避免现有接口和测试大面积回归。
2. 不建议把“有用数”直接混入 `nlp_score` 原字段语义；更稳妥的做法是保留原始模型分数，新加派生业务评分字段。
3. 进度能力不建议从 SSE 切到纯 WebSocket。当前已有 SSE 和任务状态查询接口，继续补齐轮询兜底最稳。
4. 停用词过滤要基于“精确词项”而不是粗暴删除一切否定词，避免把“不是神作但值得看”这类语义结构整体误伤。

---

## 6. 本目录新增 prompt

1. `prompts/phase-05A-review-metadata-time.md`
2. `prompts/phase-05B-spider-progress-ux.md`
3. `prompts/phase-05C-useful-weighted-sentiment.md`
4. `prompts/phase-05D-wordcloud-stopwords.md`

建议使用方式：

1. 先由开发 agent 执行 05A，完成后提交交付报告。
2. 架构侧 review 通过后再执行 05B。
3. 05C 完成后再进入 05D 做词云和回填治理。

