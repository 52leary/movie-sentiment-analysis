# Phase 03 NLP 联调指南

## 1. 启动基础服务

在仓库根目录执行：

```bash
docker compose up -d --build mysql redis backend frontend
```

确认服务都已启动：

```bash
docker compose config --services
```

期望看到：

- `mysql`
- `redis`
- `backend`
- `frontend`
- `celery-worker`（仅分析时按需启动）

## 2. 仅在分析时启动 NLP Worker

```bash
docker compose up -d --build celery-worker
```

分析完成后可停止：

```bash
docker compose stop celery-worker
```

说明：

- Worker 不常驻，避免长期占用内存
- 需要重新分析时再单独启动即可

## 3. 训练领域情感模型

训练链路为离线 CLI，不走前端页面。

```bash
docker compose exec -T backend python -m app.workers.nlp.train_sentiment
```

期望输出类似：

```text
trained sentiment model -> /app/runtime/nlp/snownlp/sentiment.marshal
```

如果模型文件不存在，运行时仍会自动回退到原生 `SnowNLP + 纠偏词表`。

## 4. 打开 NLP 调度页面

- 前端地址：`http://localhost:5173/nlp`
- 页面会自动每 5 秒轮询一次电影级进度

页面重点信息：

- 全站待分析文本数
- 全站已分析文本数
- Worker 状态
- 每部电影的总评论、已分析、处理中、待分析、失败数

## 5. 启动一部电影的分析任务

1. 进入 `/nlp`
2. 在目标电影卡片上点击“启动分析”
3. 页面会立即请求后端接口：

```text
POST /api/v1/nlp/movies/{movie_id}/analyze
```

4. 若同一电影已经有运行中的 NLP 任务，接口会直接拦截，不会重复入列

## 6. 观察任务进度

页面轮询接口：

```text
GET /api/v1/nlp/movies/progress
GET /api/v1/nlp/jobs/{job_id}
```

PM 联调时重点看：

- 进度条是否递增
- `处理中 / 待分析 / 失败` 是否变化
- 同一电影重复点击时是否被阻止重复启动

## 7. 观察 Celery Worker 日志

查看最近日志：

```bash
docker compose logs --tail=120 celery-worker
```

正常情况下会看到 worker 订阅 `nlp` 队列并执行任务。

如果评论命中了“恐怖 / 血腥 / 压抑 / 上头”等电影语境纠偏词，日志中会出现类似：

```text
nlp_bias_corrected review_id=123 raw_score=0.1800 matched_terms=恐怖,血腥 adjusted_score=0.4000 final_polarity=NEUTRAL
```

这是本阶段要求的“纠偏铁证”。

## 8. 常用排查命令

重新查看服务状态：

```bash
docker compose ps
```

单独看 worker 导入是否正常：

```bash
docker compose logs --tail=200 celery-worker
```

如果想在容器内再次训练模型：

```bash
docker compose exec -T backend python -m app.workers.nlp.train_sentiment
```

## 9. 联调通过标准

- `/nlp` 页面能展示真实电影级进度
- 能成功启动某部电影的分析任务
- 同一电影不会重复创建运行中任务
- Celery worker 不崩溃，能持续消费任务
- 日志中可观察到 `nlp_bias_corrected ...` 纠偏记录
