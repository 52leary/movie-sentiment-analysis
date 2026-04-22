# API 接口契约规范 (API_SPEC)
> **版本**: V1.0
> **维护者**: Agent A (架构师)

本规范是前后端分离协作的最高强契约。所有接口均基于 `application/json`，且必须包裹在统一的标准返回体中。

## 0. 全局统一响应格式 (Standard Response Envelope)
所有 HTTP 200 请求都必须返回以下结构：
```json
{
  "code": 200,          // 业务状态码 (200: 成功, 401: 未授权, 403: 拒绝, 500: 服务异常)
  "message": "success", // 提示信息
  "data": {}            // 真实有效载荷，数组或对象
}
```

---

## 1. 认证鉴权模块 (Auth)

### 1.1 管理员登录
* **路径**: `POST /api/v1/auth/login`
* **前置**: 无需 Token
* **Request**:
```json
{
  "username": "admin",
  "password": "password123"
}
```
* **Response**:
```json
{
  "code": 200,
  "message": "登录成功",
  "data": {
    "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "user": {
      "id": 1,
      "username": "admin",
      "role": "admin"
    }
  }
}
```

---

## 2. 大盘看板统计模块 (Dashboard)

### 2.1 获取全站综合统计
* **路径**: `GET /api/v1/dashboard/stats`
* **Response `data`**:
```json
{
  "total_movies": 128,              // 已入库电影数
  "total_reviews": 45210,           // 抓取到的评价总数
  "analyzed_reviews": 38000,        // 已完成情感分析的总数
  "pending_tasks": 3                // 队列中正在执行的爬虫任务数
}
```

### 2.2 获取近期抓取趋势图表数据 (近7日)
* **路径**: `GET /api/v1/dashboard/trend`
* **Response `data`**:
```json
{
  "dates": ["2026-03-25", "2026-03-26", "2026-03-27"],
  "series": [
    { "name": "新增评价数", "data": [120, 350, 890] },
    { "name": "新分析数", "data": [100, 300, 800] }
  ]
}
```

---

## 3. 电影库与爬虫调度模块 (Movies & Spider)

### 3.1 获取所有监控的电影列表
* **路径**: `GET /api/v1/movies`
* **查询参数**: `?page=1&size=20`
* **Response `data`**:
```json
{
  "total": 1,
  "items": [
    {
      "id": 1001,
      "douban_id": "1292052",
      "title": "肖申克的救赎",
      "poster_url": "https://img3.doubanio.com/.../p480747492.jpg",
      "rating": 9.7,
      "review_count": 8500,        // 本地系统已入库短评数
      "spider_status": "idle",     // running, pending, idle, error
      "last_crawled_at": "2026-03-31T10:00:00Z"
    }
  ]
}
```

### 3.2 触发爬虫任务 (追加或新建电影)
* **路径**: `POST /api/v1/spider/tasks`
* **Request**:
```json
{
  "target_url": "https://movie.douban.com/subject/1292052/", // 豆瓣主页链接
  "fetch_count": 200 // 期望抓取数量条数
}
```
* **Response `data`**:
```json
{
  "task_id": "c3d4e5f6-7788-...",
  "status": "pending",
  "movie_id": 1001  // 若为新电影会自动在发任务前落库并返回ID
}
```

### 3.3 请求扫码验证二维码（触发Playwright）
* **路径**: `GET /api/v1/spider/qrcode`
* **说明**: 当 Cookie 失效时，调用此接口启动浏览器获取二维码流图片
* **Response**: 二维码图像的 Base64 字符串。

### 3.4 获取某电影的真实评论明细列表
* **路径**: `GET /api/v1/movies/{id}/reviews`
* **查询参数**: `?page=1&size=50`
* **Response `data`**:
```json
{
  "total": 8500,
  "items": [
    {
      "id": 50012,
      "author": "用户A",
      "content": "自由的具象化，伟大的电影！",
      "rating_stars": 5,           // 用户原始打分 (1-5)
      "publish_time": "2008-01-01",
      "nlp_polarity": "positive", // positive, negative, neutral (若未分析则为 null)
      "nlp_score": 0.98           // 具体极性值
    }
  ]
}
```

### 3.5 重试失败的爬虫任务（按剩余数量续爬）
* **路径**: `POST /api/v1/spider/tasks/{task_id}/retry`
* **说明**: 仅允许对 `failed` / `cancelled` 的爬虫任务发起，系统会基于该任务的 `processed_reviews` 与电影当前 `next_comment_start` 自动按剩余数量续爬。
* **Response `data`**:
```json
{
  "task_id": "new-retry-task-uuid",
  "status": "pending",
  "phase": "pending",
  "movie_id": 1001,
  "target_count": 60,
  "processed_reviews": 0,
  "next_start_offset": 60,
  "resumed": true,
  "recovery_mode": false
}
```

### 3.6 触发免登录代理爬虫任务（固定 300 条）
* **路径**: `POST /api/v1/spider/guest/tasks`
* **说明**:
  * 该接口对应新增的“免登录爬取”方案。
  * 与扫码登录链路完全独立，不依赖二维码、Cookie 或 `/api/v1/spider/auth/*`。
  * 固定抓取豆瓣电影短评中的好评、一般、差评三档，各 5 页，每页 20 条，总目标为 300 条。
* **Request**:
```json
{
  "target_url": "https://movie.douban.com/subject/1292052/"
}
```
* **Response `data`**:
```json
{
  "task_id": "guest-8a21d7d0-7788-...",
  "status": "pending",
  "phase": "pending",
  "movie_id": 1001,
  "task_channel": "guest_tunnel",
  "strategy": "proxy_guest_fixed_v1",
  "target_count": 300,
  "comment_buckets": [
    { "label": "好评", "code": "h", "pages": 5, "expected_reviews": 100 },
    { "label": "一般", "code": "m", "pages": 5, "expected_reviews": 100 },
    { "label": "差评", "code": "l", "pages": 5, "expected_reviews": 100 }
  ]
}
```

### 3.7 获取免登录代理爬虫任务状态
* **路径**: `GET /api/v1/spider/guest/tasks/{task_id}`
* **Response `data`**:
```json
{
  "task_id": "guest-8a21d7d0-7788-...",
  "status": "running",
  "phase": "running",
  "movie_id": 1001,
  "task_channel": "guest_tunnel",
  "strategy": "proxy_guest_fixed_v1",
  "message": "正在抓取免登录评论",
  "status_text": "免登录抓取中 120/300",
  "target_count": 300,
  "processed_reviews": 120,
  "inserted_count": 118,
  "failed_pages": 1,
  "progress_percent": 40,
  "bucket_progress": [
    { "code": "h", "label": "好评", "requested_pages": 5, "finished_pages": 5 },
    { "code": "m", "label": "一般", "requested_pages": 5, "finished_pages": 1 },
    { "code": "l", "label": "差评", "requested_pages": 5, "finished_pages": 0 }
  ],
  "started_at": "2026-04-07T09:12:00Z",
  "finished_at": null,
  "updated_at": "2026-04-07T09:13:45Z"
}
```

### 3.8 获取免登录代理任务事件流
* **路径**: `GET /api/v1/spider/guest/tasks/{task_id}/events`
* **说明**: 使用 SSE 推送免登录爬虫任务的进度更新。事件名建议为 `guest_spider_update`。

### 3.9 获取电影列表时返回双通道活动任务
* **路径**: `GET /api/v1/movies`
* **兼容性要求**:
  * 保留既有 `active_task` 字段语义，继续表示“扫码登录方案”的活动任务。
  * 新增 `active_guest_task` 字段，仅表示“免登录代理方案”的活动任务。
* **Response `data.items[*]` 新增字段示例**:
```json
{
  "id": 1001,
  "douban_id": "1292052",
  "title": "肖申克的救赎",
  "poster_url": "https://img3.doubanio.com/.../p480747492.jpg",
  "rating": 9.7,
  "review_count": 8500,
  "spider_status": "idle",
  "last_crawled_at": "2026-03-31T10:00:00Z",
  "active_task": null,
  "active_guest_task": {
    "task_id": "guest-8a21d7d0-7788-...",
    "status": "running",
    "phase": "running",
    "task_channel": "guest_tunnel",
    "target_count": 300,
    "processed_reviews": 120,
    "inserted_count": 118,
    "progress_percent": 40
  }
}
```

---

## 4. NLP 情感分析调度模块 (NLP)

### 4.1 获取分析作业概况
* **路径**: `GET /api/v1/nlp/jobs`
* **Response `data`**:
```json
{
  "total_unprocessed": 7210, // 尚未分析的文本数
  "total_processed": 38000,
  "worker_status": "idle"    // running, idle
}
```

### 4.2 手动触发 Celery 批量情感分析任务
* **路径**: `POST /api/v1/nlp/analyze`
* **Request**:
```json
{
  "batch_size": 1000 // 一次投递任务给队列的条数
}
```
* **Response `data`**:
```json
{
  "job_id": "a1b2c3d4-...",
  "status": "dispatched"
}
```

---

## 5. 分析报告与可视化 (Reports)

### 5.1 获取某电影的情感分布极性占比 (饼图)
* **路径**: `GET /api/v1/reports/movies/{id}/sentiment`
* **Response `data`**:
```json
{
  "positive": 80.5, // 占比百分比
  "neutral": 15.0,
  "negative": 4.5
}
```

### 5.2 获取某电影的词频词云数据 (WordCloud)
* **路径**: `GET /api/v1/reports/movies/{id}/wordcloud`
* **Response `data`**:
```json
[
  { "name": "震撼", "value": 2500 },
  { "name": "自由", "value": 1800 },
  { "name": "希望", "value": 1500 },
  { "name": "救赎", "value": 1200 }
]
```
