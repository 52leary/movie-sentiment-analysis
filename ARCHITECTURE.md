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

## 4. 核心数据流防腐边界规范 (Anti-Corruption constraints)

1. **爬虫与主业务双向物理隔离**：
   爬虫模块脚本（位于 `backend/spider/`）禁止直接 Import 引入主 FastAPI 路由文件（位于 `backend/api/`）。爬虫仅被 Celery Task 触发，抓取的数据只能通过 SQLAlchemy 单向存入 MySQL，主业务仅从 MySQL 进行 SELECT，形成数据流单向闭环。
2. **Mock 先行与前端防腐**：
   前端 UI 开发 (Phase 1) 期间，所有的 HTTP 请求必须由 FastAPI 提供的 Mock 数据接口（或纯静态 Mock）接管，不依赖真实的爬虫或者数据库。只有 UI/UX 体验评审（符合现代玻璃拟态审美）通过后，方可对接真实数据 (Phase 2)。
3. **反爬漏洞POC前置**：
   在真正编写 `spider` 调度之前，必须使用独立脱壳的 `.py` 脚本成功打通豆瓣 Cookie 扫码并获取任意一部电影的数据（控制台输出）。这属于架构级卡点。
