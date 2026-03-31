# Phase 02 交付说明（Movies + Spider）

## 1. 后端入库与接口快照

以下快照来自本地 `TESTING=true + sqlite` 环境的真实调用：

```text
POST /api/v1/spider/tasks
=> {"code":200,"message":"success","data":{"task_id":"6f21a11d-9b8b-4bed-bbd0-fb1101d405ff","status":"pending","movie_id":1}}

GET /api/v1/movies
=> {"code":200,"message":"success","data":{"total":1,"items":[{"id":1,"douban_id":"1292052","title":"豆瓣电影 1292052","poster_url":null,"rating":null,"review_count":0,"spider_status":"pending","last_crawled_at":null}]}}

GET /api/v1/movies/1/reviews
=> {"code":200,"message":"success","data":{"total":1,"items":[{"id":1,"author":"PM-验证用户","content":"这是一条联调验证评论","rating_stars":5,"publish_time":null,"nlp_polarity":null,"nlp_score":null}]}}
```

任务状态流（SSE）快照：

```text
GET /api/v1/spider/tasks/{task_id}/events?max_events=2

event: spider_update
data: {"phase":"pending","message":"任务已创建，等待扫码", ...}

event: spider_update
data: {"phase":"qrcode_ready","message":"请使用豆瓣 App 扫码登录","qrcode":"data:image/svg+xml;base64,..."}
```

## 2. 人类 PM 手动自测与联调指南

1. 启动服务：
   - `docker compose up -d --build`
2. 打开前端：`http://localhost:5173/movies`
3. 点击“新建爬取任务”，填入豆瓣链接（如 `https://movie.douban.com/subject/1292052/`）并提交。
4. 页面会弹出扫码窗口：
   - 初始显示骨架屏；
   - 随后展示后端返回的 Base64 二维码；
   - 扫码完成后，看到“Cookie 挂载成功”提示并自动收起弹窗。
5. 任务完成后刷新电影卡片状态；点击电影“查看评论”：
   - Drawer 会请求 `/api/v1/movies/{id}/reviews`；
   - 可看到实时入库评论内容。

## 3. 风控熔断策略（已实现）

- 单页抓取注入随机短休眠（模拟拟人访问节奏）。
- 发生模拟 `403` 时自动降并发重试：
  - 默认并发 `3`；
  - 熔断重试并发降为 `1`，并增加等待时间。
- 评论入库前进行去重清洗（优先 `pandas`，无依赖时自动降级到纯 Python 清洗）。

