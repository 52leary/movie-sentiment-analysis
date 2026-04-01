# NLP Results Drawer Design

## Goal

在现有 `/nlp` 调度页中，为已经产生分析结果的电影提供“直接展开结果”的能力，不跳转新页面。用户点击电影卡片上的“查看结果”后，通过右侧 `Drawer` 同时看到：

- 电影级汇总分析结果
- 评论级分析明细

并且在任务仍处于分析中时，也允许打开抽屉查看已经完成的部分结果。

## Scope

### In Scope

- 在 `/nlp` 电影卡片上增加“查看结果”按钮
- 新增电影级 NLP 结果详情接口
- 在前端通过 `Drawer` 展示电影分析汇总与评论明细
- 支持分析中结果实时刷新
- 覆盖后端接口测试与前端页面测试

### Out Of Scope

- 不新增独立结果页面
- 不在本次改动中增加图表、词云、导出文件
- 不修改现有 `/movies/{movie_id}/reviews` 的职责

## Existing Context

- 当前 `/nlp` 页面已经能展示电影级任务进度与启动按钮
- 当前后端 `reviews` 表已经保存：
  - `nlp_status`
  - `nlp_polarity`
  - `nlp_score`
  - `nlp_keywords`
  - `nlp_error_message`
  - `nlp_analyzed_at`
- 当前通用影评接口 `GET /api/v1/movies/{movie_id}/reviews` 已返回基础评论数据，但不提供电影级汇总分析统计

## Approaches

### Approach A: Drawer + Dedicated Results API

在 `/nlp` 页面点击“查看结果”后，打开右侧抽屉；抽屉通过新接口一次性获取电影级汇总和评论明细。

Pros:

- 改动集中，和当前 `/nlp` 调度场景最连贯
- 前端不需要自己拼装汇总结果
- 后端职责清晰，后续可继续扩展词云、分布统计

Cons:

- 需要新增专用结果接口

### Approach B: Drawer + Reuse Existing Reviews API

抽屉直接调用已有 `GET /movies/{movie_id}/reviews`，前端再自行聚合各种统计。

Pros:

- 少一个接口

Cons:

- 前端逻辑变重
- 汇总结果和明细耦合在 UI 层，不利于后续扩展

### Approach C: Inline Expand In Card

在电影卡片下方直接展开结果区域，不使用抽屉。

Pros:

- 视觉上连续

Cons:

- 多电影场景下页面会变长
- 和当前轮询列表叠加后更杂乱

## Recommendation

采用 **Approach A: Drawer + Dedicated Results API**。

这是最符合当前 `/nlp` 调度页信息密度的做法，能保持“任务列表”和“结果查看”两条路径都清晰，同时避免把统计逻辑压到前端。

## Architecture

新增一个结果详情单元，保持现有进度链路不变：

### 1. Progress List Layer

继续使用现有 `GET /api/v1/nlp/movies/progress` 驱动主列表与轮询。

### 2. Results Detail API Layer

新增 `GET /api/v1/nlp/movies/{movie_id}/results`，返回：

- `summary`
- `reviews`

该接口只负责“单部电影结果详情”，不参与任务启动。

### 3. Frontend Drawer Layer

新增结果抽屉组件，负责：

- 打开时加载详情
- 展示汇总卡片
- 展示评论明细表
- 在任务进行中时跟随轮询刷新

## API Design

### GET `/api/v1/nlp/movies/{movie_id}/results`

Response:

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "movie": {
      "movie_id": 6,
      "title": "肖申克的救赎 短评"
    },
    "summary": {
      "total_reviews": 200,
      "done_reviews": 200,
      "processing_reviews": 0,
      "pending_reviews": 0,
      "failed_reviews": 0,
      "positive_reviews": 120,
      "neutral_reviews": 56,
      "negative_reviews": 24,
      "average_score": 0.73,
      "last_analyzed_at": "2026-04-01T04:09:45",
      "current_job_status": "SUCCESS"
    },
    "reviews": [
      {
        "id": 123,
        "author": "豆瓣用户",
        "rating_stars": 5,
        "content": "评论内容",
        "nlp_status": "DONE",
        "nlp_polarity": "POSITIVE",
        "nlp_score": 0.88,
        "nlp_keywords": ["演技", "配乐"],
        "nlp_analyzed_at": "2026-04-01T04:09:40",
        "nlp_error_message": null
      }
    ]
  }
}
```

### Query Parameters

- `limit: int = 50`

当前先支持返回最近 `N` 条结果，默认 50 条。这样能控制抽屉内信息量，也避免一次带出全量评论。

## Backend Design

新增一个服务层方法负责结果详情聚合：

- 电影是否存在校验
- 单部电影评论统计
- 情感标签计数
- 平均情感分计算
- 最近分析时间提取
- 最近 `N` 条评论结果明细查询

结果明细排序规则：

- `nlp_analyzed_at desc`
- 再按 `id desc`

返回记录范围：

- `DONE`
- `FAILED`
- `PROCESSING`
- `PENDING`

其中：

- `DONE` 显示完整结果
- `FAILED` 显示错误信息
- `PROCESSING / PENDING` 弱化展示，表示该电影正在继续分析

## Frontend Design

### Card Actions

每部电影卡片新增：

- `启动分析`
- `查看结果`

按钮启用规则：

- 当 `done_reviews > 0` 或 `processing_reviews > 0` 或 `failed_reviews > 0` 时可点
- 否则置灰

### Drawer Content

顶部：

- 电影标题
- 当前任务状态标签
- 分析中提示文案

汇总区：

- 总评论
- 已分析
- 处理中
- 待分析
- 失败
- 正向数
- 中性数
- 负向数
- 平均情感分
- 最近分析时间

明细区：

- 使用 `Element Plus` 表格
- 列包括：
  - 作者
  - 星级
  - 情感标签
  - 分数
  - 关键词
  - 评论内容
  - 分析时间
  - 错误信息

### Refresh Behavior

- 打开抽屉时立即请求一次详情
- 抽屉打开且电影状态是 `STARTED` 时，每 5 秒刷新一次详情
- 抽屉关闭时停止详情刷新
- 主列表轮询保留不变

## Error Handling

- 电影不存在：返回 404
- 结果为空但电影存在：返回空 `reviews` 与有效 `summary`
- 详情拉取失败：抽屉显示错误态，并保留重试入口
- 分析中无已完成结果：允许打开抽屉，但列表为空，顶部展示“分析进行中”

## Testing Strategy

### Backend

- 结果详情接口返回正确汇总字段
- 正中负向计数正确
- 平均分计算正确
- 分析中电影可返回部分结果
- 失败评论会在明细中返回错误信息

### Frontend

- 点击“查看结果”可打开抽屉
- 抽屉展示汇总卡片和明细表
- 分析中状态会继续刷新结果
- 无结果电影按钮禁用

## Acceptance Criteria

- `/nlp` 页面中可直接查看某部电影的分析结果
- 不需要跳转新页面
- 结果抽屉同时展示汇总和明细
- 分析进行中允许查看已完成部分
- 汇总数字与数据库一致
- 已完成真实电影（如 `movie_id=5/6/7`）可以直接打开查看结果

## Risks And Mitigations

### Risk: 抽屉一次展示过多评论导致拥挤

Mitigation:

- 首版默认限制返回最近 50 条
- 后续需要时再增加分页或“查看更多”

### Risk: 轮询导致主列表与抽屉重复请求

Mitigation:

- 主列表与结果详情分开请求
- 仅在抽屉打开且任务进行中时刷新详情

### Risk: 前端列表和详情统计不一致

Mitigation:

- 电影级汇总统一由后端聚合
- 前端只负责展示
