# 系统架构设计契约 (ARCHITECTURE)
> **版本**: V2.0
> **维护者**: Agent A (架构师)
> **状态**: 已锁定 (Phase 0)

## 1. 顶层架构设计模式
本项目采用**全分离、微服务化容器编排、强反爬解耦**的架构模式。系统分为四大独立域：前端交互域、核心业务域、高并发爬虫域、异步NLP分析域。各域之间通过 RESTful API 和 数据库/消息队列 形成松耦合，绝不产生直接的代码级函数调用依赖。

## 2. 全量技术栈契约

| 领域 | 核心技术栈 | 版本约束 | 说明 |
| :--- | :--- | :--- | :--- |
| **前端展现层** | Vue 3 (Composition API) | `^3.4.0` | 采用 Vite 构建。 |
| | Element Plus | `latest` | 组件库，需深度重写样式至圆角玻璃拟态。 |
| | Apache ECharts | `^5.5.0` | 图表引擎。 |
| **后端业务层** | Python FastAPI | `^0.110.0` | 提供高并发异步 API 接口。 |
| | SQLAlchemy (Async) | `^2.0` | ORM，使用异步模式。 |
| | PyJWT | `^2.8.0` | 角色与鉴权。 |
| **数据持久层** | MySQL | `8.0` | 结构化数据存储引擎。 |
| **异步调度层** | Celery + Redis | `latest` | 承接爬虫指令流转与 NLP 耗时分析任务。 |
| **独立爬虫层** | Playwright for Python | `latest` | 无头浏览器环境，使用异步并发。 |
| | playwright-stealth | `latest` | 隐身防风控插件。 |
| **NLP 分析层** | SnowNLP + Jieba | `latest` | 中文情感极性计算与特征切词。 |

## 3. 容器化微服务拓扑拓扑 (Docker Orchestration)
本系统必须全部在 Docker 环境中运行以确保彻底防腐隔离与易部署性。

### 3.1 容器群服务规划 (`docker-compose.yml`)
1. **`mysql_db`**: MySQL 8.0 实例。
2. **`redis_cache`**: Redis 实例，用作 Celery Broker 和 Backend，以及接口限流缓存。
3. **`backend_api`**: FastAPI 主服务。**通过 Volume 挂载本地代码实现热更**。
4. **`frontend_ui`**: Node 容器，运行 Vite Dev Server 暴露前端。**通过 Volume 挂载本地代码实现热更**。
5. **`celery_worker_spider`**: 专属爬虫 Worker，内置 Playwright 与 Chromium 环境。
6. **`celery_worker_nlp`**: 专属 NLP Worker，负责高负载的 CPU 密集型语义分析任务。

### 3.2 共享数据卷 (Volumes) 挂载策略
* **`db_data`**: 挂载到 `mysql_db` (`/var/lib/mysql`)，持久化应用数据。
* **`redis_data`**: 挂载到 `redis_cache` (`/data`)，持久化队列状态。
* 🔥 **`crawler_auth_data`**: （防腐解耦核心）这是一个共享挂载目录，**同时挂载至 `backend_api` 和 `celery_worker_spider`**。
  * 前端触发扫码登录后，`backend_api` 将二维码图片和后续获取的 Cookie 序列化文件存入此卷。
  * `celery_worker_spider` 运行时直接从此卷读取最新的 `.json` Cookie 环境文件拉起无头浏览器，从而避开主业务重启导致会话失效的灾难，实现彻底的物理隔离。

## 3.3 新增独立免登录爬虫子域 (Guest Tunnel Spider)

针对豆瓣电影短评新增一条**完全独立于扫码登录方案**的采集子域。该子域的设计目标不是取代现有扫码 Cookie 方案，而是在当前爬虫页中新增一个“免登录爬取”入口，以“隧道代理 + 免登录访问”的方式抓取固定范围的短评数据。

### 3.3.1 设计目标
1. **与原扫码方案完全隔离**：不得复用扫码认证状态机、Cookie 读写文件、二维码会话轮询逻辑。
2. **接口分域**：所有免登录方案接口必须收敛到 `/api/v1/spider/guest/*` 前缀，不得混入现有 `/api/v1/spider/auth/*` 链路。
3. **运行时独立**：在当前代码结构中，允许与现有后端进程同仓部署，但必须拥有独立的 `guest_spider_service`、`guest_engine`、任务标识与前端状态缓存键。
4. **数据兼容主业务**：抓取出的评论允许继续落入既有评论表供 NLP 与报表使用，但必须可追溯其来源方案。

### 3.3.2 固定抓取策略 (锁定 V1)
免登录方案 V1 不做动态配置，统一锁定为以下规则：
1. 评论桶固定为三档：好评 `percent_type=h`、一般 `percent_type=m`、差评 `percent_type=l`。
2. 每档抓取 `5` 页，每页 `20` 条。
3. 单任务理论目标总数固定为 `300` 条。
4. 页面偏移固定为 `start=0/20/40/60/80`。

### 3.3.3 包结构与职责边界
建议新增以下实现单元：
1. `backend/app/services/guest_spider_service.py`
   负责免登录任务创建、状态维护、事件发布、任务执行编排。
2. `backend/app/workers/crawler/guest_engine.py`
   负责代理接入、Playwright 上下文构建、固定 15 个评论页的抓取与解析。
3. `backend/app/api/routes/spider_guest.py`
   负责暴露独立的 REST 接口与 SSE 事件流。
4. `frontend/src/components/movies/GuestTaskDialog.vue`
   负责免登录任务独立弹窗，不复用扫码任务弹窗。
5. `frontend/src/components/movies/GuestSpiderTaskPanel.vue`
   负责免登录任务独立进度展示。

### 3.3.4 数据与状态隔离约束
1. **不得复用扫码认证态**：
   `guest_spider_service` 禁止调用现有 `SpiderService.ensure_auth_ready()`。
2. **不得复用扫码 UI 状态**：
   前端不得在免登录任务提交前触发“人工扫码验证”弹窗。
3. **不得污染原续爬游标**：
   免登录方案禁止读写 `movies.next_comment_start` 作为主游标。该字段仅保留给原扫码方案。
4. **任务存储必须可区分方案来源**：
   若继续使用现有 `tasks` 表，至少需要增加 `task_channel` 或等价字段，显式标明 `auth_cookie` / `guest_tunnel`。
   若本阶段改动数据库成本可接受，优先新增独立表 `guest_spider_tasks`，以实现更彻底的物理隔离。
5. **评论来源可追溯**：
   评论表应补充 `crawler_source`、`comment_bucket` 或等价字段，至少能区分评论来自 `guest_tunnel` 方案以及所属评论桶。

### 3.3.5 配置防腐墙
免登录方案禁止复用现有 `CRAWLER_PROXY_*` 或扫码方案环境变量名。必须使用独立配置键，例如：
* `GUEST_SPIDER_USE_PLAYWRIGHT`
* `GUEST_SPIDER_PROXY_SERVER`
* `GUEST_SPIDER_PROXY_USERNAME`
* `GUEST_SPIDER_PROXY_PASSWORD`
* `GUEST_SPIDER_PAGES_PER_BUCKET`
* `GUEST_SPIDER_PAGE_SIZE`

上述变量的真实凭据仅允许存放在 `.env` 或部署平台密钥管理中，不得写入版本库文档。

## 4. 核心数据流防腐边界规范 (Anti-Corruption constraints)

1. **爬虫与主业务双向物理隔离**：
   爬虫模块脚本（位于 `backend/spider/`）禁止直接 Import 引入主 FastAPI 路由文件（位于 `backend/api/`）。爬虫仅被 Celery Task 触发，抓取的数据只能通过 SQLAlchemy 单向存入 MySQL，主业务仅从 MySQL 进行 SELECT，形成数据流单向闭环。
2. **Mock 先行与前端防腐**：
   前端 UI 开发 (Phase 1) 期间，所有的 HTTP 请求必须由 FastAPI 提供的 Mock 数据接口（或纯静态 Mock）接管，不依赖真实的爬虫或者数据库。只有 UI/UX 体验评审（符合现代玻璃拟态审美）通过后，方可对接真实数据 (Phase 2)。
3. **反爬漏洞POC前置**：
   在真正编写 `spider` 调度之前，必须使用独立脱壳的 `.py` 脚本成功打通豆瓣 Cookie 扫码并获取任意一部电影的数据（控制台输出）。这属于架构级卡点。
4. **双爬虫方案禁止补丁式混合**：
   现有扫码登录方案与新增免登录代理方案不得通过在同一个 Service 中添加布尔分支的方式耦合。若共享任何代码，只允许共享纯函数级 DOM 清洗工具，不允许共享认证态、任务态或页面交互状态机。
