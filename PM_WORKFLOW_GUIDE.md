# 联调操作指南 (PM_WORKFLOW_GUIDE)
> **版本**: V2.0
> **维护者**: Agent A (架构师)

本指南针对**人类 PM / QA 测试工程师**编写，指导您在 Agent B 交付代码后，如何拉起服务、进行验收测试与环境排障。

## 🔴 核心警告与防腐原则
1. **不要越权直接指挥 Agent B 修改代码架构**：如果在测试中遇到需求不统一、跑不通的流程，请带着具体的错误日志回来找 Agent A（我）。只有经过设计的补丁才能发给开发者。
2. **Phase 01 只有三个基础服务**：当前阶段只启用 `mysql`、`backend`、`frontend`，不包含 Redis / Celery / 爬虫容器。

## 1. 启动并测试基础容器群 (Phase 1 验收)

### 1.1 全局环境拉起
当 Agent B 宣布基建搭建完毕后，在项目根目录执行：
```bash
docker compose up -d --build
```
这个过程会拉起三个容器：`movie-demo-mysql`、`movie-demo-backend`、`movie-demo-frontend`。

### 1.2 服务健康验证
前往浏览器访问：
* 前端登录页：`http://localhost:5173/login`
* 前端关键路由：`/dashboard`、`/movies`、`/nlp`、`/reports`
* 后端 Swagger：`http://localhost:8000/docs`

建议再执行以下检查命令：
```bash
docker compose exec -T mysql mysql -uroot -proot1234 -D movie_review_demo -e "SHOW TABLES;"
curl http://localhost:8000/api/v1/dashboard/stats
curl http://localhost:8000/api/v1/movies
curl http://localhost:8000/api/v1/reports/movies/1001/wordcloud
```
如果返回结构均为 `code/message/data`，并且表里存在 `movies/reviews/tasks`，说明 Phase 01 基础搭建达标。

### 1.3 仅前端本地检查（可选）
如果 PM 只想快速看静态页面细节，不跑容器也可以：
```bash
cd frontend
npm install
npm run dev
```
然后访问 `http://localhost:5173/login` 并切换各路由检查视觉一致性。

---

## 2. 功能联调：豆瓣反爬与扫码挂载 (Phase 2 重难点)

这是本课题最脆弱的一环，需要您亲自参与。爬虫服务由于涉及扫码过验证，属于“半自动化”测试。

### 2.1 触发扫码流程
由于豆瓣存在严格的滑块或登录验证：
1. 请进入前端页面的 `/movies`。
2. 点击右上角醒目的黄色按钮：**“人工扫码验证 (获取 Cookie 持久化)”**。
3. 等待接口返回二维码并被弹窗渲染出。
4. 👉 请您拿出手机，打开**豆瓣 App** 进行扫码授权。

### 2.2 验证脱壳数据写入
授权通过后，系统会在 Docker 映射的物理目录 `./crawler_auth_data` 下生成类似于 `state.json` 的会话文件。请检查是否存在。存在即代表**防腐网关挂载成功**。
您可以发起一个爬取任务测试，如果后台能看到数据增长到前台列表即为过关。否则请带志报告给 Agent A 进行重新调测“防反爬等待阈值”。

---

## 3. 功能联调：NLP 模型调度 (Phase 3)

1. 点击 `/nlp` 页面，尝试选中一些“未分析”条目。
2. 点击 **“启动 Celery 极性分析计算”** 按钮。
3. 请使用 `docker logs celery_worker_nlp -f` 观察日志。若看到类似 `[Jieba] 正在提取词汇`，说明队列运转正常。随后刷新前端，状态应当转为绿色的“已分析”。

---

## 4. 常见排障 (Troubleshooting)

**问题：前端代码改了没生效？**
**解答**：检查 `docker-compose.yml` 中 `frontend` 容器的 `volumes` 路径是否正确。重启可以使用 `docker-compose restart frontend`。

**问题：日志报错 "playwright._impl._api_types.TimeoutError"？**
**解答**：爬虫遇到了豆瓣反爬虫强力拦截。此时请联系 Agent A，不要让 Agent B 盲目加重试机制，而是可能需要修改长休眠或拟真滑动策略。

**问题：如何彻底清除数据库重来？**
**解答**：执行：
```bash
docker-compose down -v
```
**警告：`-v` 会摧毁挂载的 db_data 持久化卷！** 清洗完毕后请重新拉起。
