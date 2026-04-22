你现在在项目 `C:\Users\23107\Desktop\电影口碑分析系统demo2` 中继续开发。

## 当前目标
执行 **阶段二：电影口碑可视化模块标准版实现**。

上一阶段已经完成：
- NLP 业务流收敛为二分类
- `nlp_score` 表示正向概率
- `NlpResultsDrawer` 已支持更好的查看体验、分页、排序、评分过滤

这一轮只做 `/reports` 页面真实化，不要回头再改三分类方案。

---

## 必须先读的上下文

### 架构与契约
- `ARCHITECTURE.md`
  - 第 1 章节：顶层架构设计模式
  - 第 2 章节：全量技术栈契约
  - 第 4 章节：核心数据流防腐边界规范
- `API_SPEC.md`
  - 第 0 章节：统一响应格式
  - 第 5 章节：分析报告与可视化
- `前端页面设计.md`
  - 第 1 章节：颜色、圆角、阴影、留白、字体
  - 第 3.5 章节：电影口碑可视化分析报告页设计
  - 第 4 章节：交付约束

### 已确认的前序设计
- `docs/superpowers/specs/2026-04-02-phase-03c-binary-nlp-and-drawer-ux-design.md`
- `docs/superpowers/plans/2026-04-02-phase-03c-binary-nlp-and-drawer-ux.md`

你还需要基于当前已完成的二分类结果结构继续推进。

---

## 当前工作区注意事项
请先自己执行 `git status` 检查工作区。当前工作区里已有很多未提交改动，包含历史三分类尝试和当前阶段结果。

你必须遵守：
1. 不要回滚用户或其他 agent 的改动
2. 只在本任务涉及的文件范围内工作
3. 如果历史三分类逻辑仍残留在 `/reports` 路径上，请按本轮二分类目标做定向调整
4. 不要粗暴重置整个文件

---

## 本轮明确范围

### 要做
1. `/reports` 页面从 Mock 改成真实数据驱动
2. 页面展示：
   - 电影信息卡
   - 概览统计卡
   - 二分类情感分布图
   - 词云
   - 代表性评论
3. 去掉 `/reports` 页面中的中性展示
4. 尽量复用现有 NLP 聚合结果
5. 页面处理 `loading / empty / error / ready` 状态

### 不做
1. 不做时间趋势图
2. 不做 `/reports` 页里的评论分页大列表
3. 不接 LLM
4. 不改爬虫链路
5. 不再尝试恢复三分类

---

## 业务口径

### 情感分类
`/reports` 页必须和当前 NLP 模块保持一致：
- `POSITIVE`
- `NEGATIVE`

不再展示 `NEUTRAL`。

### 分值语义
- `nlp_score` = 正向概率
- 越高越积极
- 越低越消极

### 可视化语义
- 正向：绿色
- 负向：红色
- 不再出现中性灰色块作为情感类别

---

## 推荐技术路线

### 后端
优先复用现有：
- `backend/app/services/nlp_results_service.py`

推荐在 `reports` 路由层做轻量适配，不要新造一套完全独立的报表口径。

建议新增或改造一个总览接口，例如：
- `GET /api/v1/reports/movies/{movie_id}/overview`

这个接口建议返回：

- `movie`
- `summary`
- `sentiment_distribution`
- `wordcloud`
- `representative_reviews`

保留现有：
- `/reports/movies/{movie_id}/sentiment`
- `/reports/movies/{movie_id}/wordcloud`

可以兼容，但 `ReportsView` 建议优先用 `overview`。

### 前端
推荐组件拆分：

- `frontend/src/views/ReportsView.vue`
- `frontend/src/components/reports/ReportHeroCard.vue`
- `frontend/src/components/reports/ReportSummaryCards.vue`
- `frontend/src/components/reports/SentimentChart.vue`
- `frontend/src/components/reports/WordcloudPanel.vue`
- `frontend/src/components/reports/RepresentativeReviews.vue`
- `frontend/src/api/reports.js`

如果你认为组件名需要微调，可以调整，但结构职责要清晰。

---

## 页面结构要求

### 第一层：电影信息与概览
展示：
- 海报
- 标题
- 基础说明
- 概览统计卡

统计卡至少包括：
- 总评论数
- 已分析评论数
- 正向评论数
- 负向评论数

可选再加：
- 平均正向概率
- 最近分析时间

### 第二层：双图表区
左侧：
- 二分类情感分布环形图

右侧：
- 词云

### 第三层：代表性评论区
展示两张评论卡：
- 正向代表评论
- 负向代表评论

每张评论卡建议显示：
- 作者
- 星级
- 分析评分
- 置信度
- 评论摘要正文

---

## 优先查看的现有文件

### 后端
- `backend/app/api/routes/reports.py`
- `backend/app/services/nlp_results_service.py`
- `backend/app/api/routes/nlp.py`
- `backend/app/services/nlp_progress_service.py`

### 前端
- `frontend/src/views/ReportsView.vue`
- `frontend/src/components/reports/SentimentChart.vue`
- `frontend/src/components/reports/WordcloudPanel.vue`

### 可能需要补的 API 层
- `frontend/src/api/reports.js`

---

## 必须处理的问题

### 1. 去掉中性残留
当前 `/reports` 路径上很可能还存在：
- `neutral`
- 三分类图表静态数据
- 中性占比展示

这些都要改成二分类。

### 2. 去掉 Mock
当前 `ReportsView.vue` 仍然是静态电影信息和静态图表。  
要改成真实请求 + 状态驱动页面。

### 3. 图表组件改成纯数据驱动
`SentimentChart.vue` 和 `WordcloudPanel.vue` 不能再内嵌假数据。  
应改成通过 `props` 接收数据后渲染。

### 4. 代表性评论落地
后端若当前 `representative_reviews` 结构不适合前端，允许做轻量结构整理，但不要重复做复杂聚合。

---

## 推荐返回结构
如果你新增 `/overview`，建议返回结构如下：

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "movie": {
      "movie_id": 1,
      "title": "示例电影"
    },
    "summary": {
      "total_reviews": 320,
      "done_reviews": 300,
      "pending_reviews": 15,
      "failed_reviews": 5,
      "positive_reviews": 210,
      "negative_reviews": 90,
      "average_score": 0.68,
      "last_analyzed_at": "2026-04-02T10:00:00",
      "current_job_status": "SUCCESS"
    },
    "sentiment_distribution": {
      "positive": { "count": 210, "ratio": 70.0 },
      "negative": { "count": 90, "ratio": 30.0 }
    },
    "wordcloud": [
      { "name": "演技", "value": 18 }
    ],
    "representative_reviews": {
      "positive": {
        "id": 101,
        "author": "用户A",
        "content": "……",
        "rating_stars": 5,
        "nlp_score": 0.93,
        "nlp_confidence": 0.91
      },
      "negative": {
        "id": 205,
        "author": "用户B",
        "content": "……",
        "rating_stars": 2,
        "nlp_score": 0.12,
        "nlp_confidence": 0.89
      }
    }
  }
}
