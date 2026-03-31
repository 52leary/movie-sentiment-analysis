# 第一阶段基础搭建设计说明（Phase 01）

**日期：** 2026-04-01

## 一、背景

本文档用于固化电影口碑分析系统第一阶段的设计结论。本阶段的目标是先完成开发基础设施和前端静态页面骨架，并且严格遵守当前阶段只落地三个开发服务的边界：

- `mysql`
- `backend`
- `frontend`

## 二、阶段目标

本阶段需要交付一个可运行、可演示、可继续扩展的基础工程，满足以下要求：

- 通过 Docker Compose 启动前后端与数据库开发环境，并支持热更新
- 使用 SQLAlchemy 模型在 MySQL 中创建核心业务表
- 提供与 [API_SPEC.md](c:\Users\23107\Desktop\电影口碑分析系统demo2\API_SPEC.md) 对齐的 FastAPI Mock 接口
- 按照 [前端页面设计.md](c:\Users\23107\Desktop\电影口碑分析系统demo2\前端页面设计.md) 和 [前端UI风格报告.md](c:\Users\23107\Desktop\电影口碑分析系统demo2\前端UI风格报告.md) 完成整套 Vue 3 静态页面骨架
- 输出可截图、可给 PM 检阅的关键路由页面

## 三、范围边界

### 3.1 本阶段范围内

- 编写根目录 `docker-compose.yml`
- 编写 `backend/Dockerfile.dev` 与 `frontend/Dockerfile.dev`
- 使用 bind mount 机制将本地源码目录挂载进前后端容器
- 搭建 FastAPI 基础工程与异步 SQLAlchemy 连接
- 建立核心数据模型：`Movie`、`Review`、`Task`
- 在应用启动时执行 `Base.metadata.create_all`
- 按模块建立认证、看板、电影、爬虫、NLP、报告等 Mock 路由
- 搭建 Vue 3 工程、路由、布局骨架与静态页面
- 引入 Element Plus 与 ECharts，并完成基于 Mock 数据的界面渲染
- 补充 PM 查看静态 UI 的运行说明

### 3.2 本阶段范围外

- Redis、Celery Worker、Playwright 爬虫、NLP 实际分析链路
- 真实 JWT 鉴权与权限校验
- 基于数据库真实读写的业务接口逻辑
- SSE / WebSocket 实时数据推送
- Alembic 迁移体系
- 生产环境镜像和部署加固

## 四、已确认方案

本阶段采用“阶段均衡方案”：

1. 服务数量严格控制在 `mysql + backend + frontend`
2. 目录结构一次性搭对，为后续 Phase 02 / Phase 03 留出扩展空间
3. 数据库表本阶段真实创建，但接口层先返回 Mock 数据
4. 前端页面本阶段完整静态落地，但重业务逻辑延后

这样既不会让 `Phase 01` 失控，也能避免后续阶段推倒重来。

## 五、仓库结构设计

```text
.
|-- docker-compose.yml
|-- backend/
|   |-- Dockerfile.dev
|   |-- requirements.txt
|   `-- app/
|       |-- main.py
|       |-- core/
|       |   `-- config.py
|       |-- db/
|       |   |-- base.py
|       |   `-- session.py
|       |-- models/
|       |   |-- movie.py
|       |   |-- review.py
|       |   `-- task.py
|       |-- schemas/
|       |   |-- common.py
|       |   |-- auth.py
|       |   |-- dashboard.py
|       |   |-- movies.py
|       |   |-- nlp.py
|       |   `-- reports.py
|       |-- api/
|       |   `-- routes/
|       |       |-- auth.py
|       |       |-- dashboard.py
|       |       |-- movies.py
|       |       |-- spider.py
|       |       |-- nlp.py
|       |       `-- reports.py
|       `-- mock/
|           |-- auth.py
|           |-- dashboard.py
|           |-- movies.py
|           |-- nlp.py
|           `-- reports.py
`-- frontend/
    |-- Dockerfile.dev
    |-- package.json
    |-- vite.config.js
    `-- src/
        |-- main.js
        |-- App.vue
        |-- router/
        |   `-- index.js
        |-- layouts/
        |   `-- AppLayout.vue
        |-- views/
        |   |-- LoginView.vue
        |   |-- DashboardView.vue
        |   |-- MoviesView.vue
        |   |-- NlpView.vue
        |   `-- ReportsView.vue
        |-- components/
        |   |-- layout/
        |   |-- dashboard/
        |   |-- movies/
        |   `-- reports/
        |-- mock/
        |   `-- api.js
        `-- assets/
            `-- styles/
                |-- tokens.scss
                |-- global.scss
                `-- element-overrides.scss
```

该结构的目的不是提前把所有未来模块做完，而是把“边界”先搭对：

- 后端路由、模式、Mock 数据分离
- 前端布局、页面、组件、样式、Mock 数据分离
- 当前阶段轻量，后续阶段可直接往里加真实逻辑

## 六、容器与运行时设计

### 6.1 Docker Compose 服务

`docker-compose.yml` 只定义三个服务：

- `mysql`
- `backend`
- `frontend`

### 6.2 MySQL 服务

- 基于 `mysql:8.0`
- 使用命名卷挂载 `/var/lib/mysql`
- 对外暴露 `3306`
- 不引入初始化 SQL 文件，先通过 ORM 模型建表

### 6.3 后端服务

- 基于 `backend/Dockerfile.dev` 构建
- 容器内运行 `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`
- 通过 bind mount 挂载本地 `./backend`
- 使用环境变量连接 MySQL

### 6.4 前端服务

- 基于 `frontend/Dockerfile.dev` 构建
- 容器内运行 Vite 开发服务器，并监听 `0.0.0.0`
- 通过 bind mount 挂载本地 `./frontend`
- 暴露前端开发端口供浏览器访问

## 七、后端设计

### 7.1 应用结构

FastAPI 采用轻量分层结构：

- `core`：运行配置
- `db`：数据库基类与会话管理
- `models`：ORM 模型
- `schemas`：请求与响应结构
- `api/routes`：路由模块
- `mock`：假数据生成逻辑

这样做的目的是保证路由层足够薄，后续把 Mock 替换成真实服务时，不需要推翻整体结构。

### 7.2 数据模型

本阶段建立三个核心模型：

#### Movie

- `id`
- `douban_id`
- `title`
- `poster_url`
- `rating`
- `release_year`
- `review_count`
- `spider_status`
- `last_crawled_at`
- `created_at`
- `updated_at`

#### Review

- `id`
- `movie_id`
- `author`
- `content`
- `rating_stars`
- `publish_time`
- `nlp_polarity`
- `nlp_score`
- `created_at`

#### Task

- `id`
- `task_uuid`
- `movie_id`
- `task_type`
- `status`
- `target_url`
- `fetch_count`
- `message`
- `created_at`
- `updated_at`

其中 `Task.task_uuid` 用于对应接口层返回的任务编号，后续接 Celery 时可以平滑延续，不需要改表。

### 7.3 建表策略

第一阶段采用“启动即建表”的方式：

1. FastAPI 启动时创建异步数据库连接
2. 执行 `Base.metadata.create_all`
3. 通过 MySQL 中的真实表结构证明模型已落库

本阶段不引入 Alembic，避免为了基础搭建增加额外复杂度。

### 7.4 API 行为约束

所有接口统一返回标准响应壳：

```json
{
  "code": 200,
  "message": "success",
  "data": {}
}
```

接口路径和字段名严格遵守 [API_SPEC.md](c:\Users\23107\Desktop\电影口碑分析系统demo2\API_SPEC.md)，但本阶段的数据内容先使用 Mock 值。

计划提供的路由包括：

- `POST /api/v1/auth/login`
- `GET /api/v1/dashboard/stats`
- `GET /api/v1/dashboard/trend`
- `GET /api/v1/movies`
- `GET /api/v1/movies/{id}/reviews`
- `POST /api/v1/spider/tasks`
- `GET /api/v1/spider/qrcode`
- `GET /api/v1/nlp/jobs`
- `POST /api/v1/nlp/analyze`
- `GET /api/v1/reports/movies/{id}/sentiment`
- `GET /api/v1/reports/movies/{id}/wordcloud`

Mock 数据逻辑集中放在 `backend/app/mock/`，避免把大段字典直接堆进路由函数。

## 八、前端设计

### 8.1 视觉方向

前端视觉方向已确认采用 `A` 方案：

- 登录页使用冷色渐变毛玻璃风格
- 后台采用白底侧栏、浅灰内容区
- 主品牌色固定为 `#4480F7`
- 四色概览卡片使用蓝、橙、绿、紫
- 全局弱化边框，强调大圆角和轻阴影

### 8.2 样式约束

前端要先建立全局设计变量，再覆盖 Element Plus 默认样式，重点约束如下：

- 卡片圆角统一在 `12px` 到 `16px`
- 卡片、面板、表格去掉硬边框，改用 `box-shadow`
- 模块间通过留白分隔，不靠粗线条
- 字体族采用 `"Inter", "Helvetica Neue", "PingFang SC", "Microsoft YaHei", sans-serif`

### 8.3 路由规划

- `/login`
- `/dashboard`
- `/movies`
- `/nlp`
- `/reports`

除 `/login` 外，其余页面共用统一后台布局壳。

### 8.4 页面职责

#### 登录页

- 全屏渐变背景
- 居中的毛玻璃登录卡片
- 用户名、密码输入框
- 登录中按钮加载态
- 成功后跳转到 `/dashboard`

#### 数据看板页

- 顶部四色概览卡片
- 一块趋势图区域，使用 Mock 的 ECharts 数据
- 一组辅助统计卡片
- 最近添加电影的卡片式列表

#### 电影管理页

- 顶部操作区，包含“新建爬取任务”和“人工扫码验证”
- 静态电影列表块，展示海报、状态、评论数等信息
- 预留“查看评论”抽屉与“追加爬取”入口

#### NLP 调度页

- 展示已分析 / 未分析状态概况
- 展示作业进度信息
- 提供启动分析的主按钮

#### 报告分析页

- 顶部电影选择信息卡
- 情感分布环形图
- 趋势图
- 词云图

### 8.5 前端数据策略

本阶段前端允许直接使用本地 Mock 模块渲染页面，但字段命名必须与后端 API 保持一致。同时保留一层轻量的数据访问封装，后续切换为真实接口时不重写页面组件。

## 九、数据流设计

第一阶段的数据流保持简单、可控：

1. 前端按路由进入页面
2. 页面通过本地 Mock 或轻量 API 封装获取展示数据
3. 后端并行提供协议正确的 Mock 接口
4. 后端启动时真实创建数据库表

这样可以同时满足：

- 前端静态页面先完成并可评审
- 后端接口协议先对齐
- 数据库基础设施已打底

## 十、错误处理原则

本阶段只做必要的清晰反馈，不追求完整容错体系：

- 登录页有基础表单校验与按钮加载状态
- 电影管理页和其他操作弹窗有 Mock 成功反馈
- 后端连接或建表失败时，容器日志可直接定位问题
- 前端统一按 `code / message / data` 结构解析响应

## 十一、验收方式

当以下内容全部成立时，可视为第一阶段达到交付标准：

- `docker compose up` 可以启动 `mysql`、`backend`、`frontend`
- MySQL 中已存在核心模型对应的数据表
- FastAPI Mock 接口返回的 JSON 结构符合接口契约
- 前端关键路由能完整展示静态页面
- 已产出 `/login`、`/dashboard`、`/movies`、`/nlp`、`/reports` 的截图
- 已提供给 PM 的本地运行和查看说明

## 十二、风险与应对

### 风险 1：前端样式退回默认 Element Plus 风格

应对：先写全局设计变量和组件库覆盖样式，再开发页面，避免默认边框和默认圆角污染界面。

### 风险 2：后端 Mock 数据与接口契约漂移

应对：将 Mock 数据结构集中管理，并严格以 [API_SPEC.md](c:\Users\23107\Desktop\电影口碑分析系统demo2\API_SPEC.md) 为字段基准。

### 风险 3：启动即建表方案掩盖后续迁移需求

应对：明确该策略只服务于第一阶段，后续正式进入演进阶段时再补充 Alembic。

## 十三、后续衔接

在本设计文档获批后，下一步进入实现计划编写。实现阶段必须继续遵守以下三条不变约束：

- 只落地 `mysql + backend + frontend` 三个服务
- 前端维持已确认的浅色玻璃拟态视觉方向
- 采用“真实建表、Mock 接口、静态 UI”这一阶段策略
