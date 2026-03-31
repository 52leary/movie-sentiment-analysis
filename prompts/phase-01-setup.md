# 阶段开发：Phase 01 - 基础设施搭建与前端完整静态页面 (发给 Agent B)

## 🎯 任务目标
Agent B，本阶段你的核心任务是**搭基础环境**和**画皮（写完前端静态骨架）**。
系统采取“基建第一，逻辑后置”的策略。你需要建立前后端的代码骨架，设计好数据库 Schema，并把所有按照《前端页面设计》规划的 Vue3 页面先静态地开发出来（可以使用 Mock 数据渲染 Echarts 或列表，不要写重度的真实业务逻辑）。

## 📚 依赖上下文
- `ARCHITECTURE.md`: 服务拓扑结构和技术栈。
- `API_SPEC.md`: API JSON 格式（供你编写 Mock 数据依据）。
- `前端页面设计.md` & `前端UI风格报告.md`: 你的前端 CSS 及卡片圆角/组件布局的【最高约束依据】！

## 🛠️ 具体执行步骤 (The Plan)

0. **全局容器化编排 (Docker Compose Base)**
   - 在项目根目录创建 `docker-compose.yml` 大基座文件。
   - 编排基础服务：`db` (MySQL 8.0)。必须为 db 配置映射 `volumes` 以确保数据持久化不丢失。
   - 编排核心开发服务：`frontend` (使用 Node 镜像代理 Vite) 和 `backend` (使用 Python 代理 Uvicorn)。编写对应的 `Dockerfile.dev`。
   - **核心约束**：将宿主机本地的 `./frontend` 和 `./backend` 源码文件夹通过 Bind Mount 挂载进容器的工作目录中。开发过程必须跑在容器内且支持热刷新（无需每次写代码都重新 build 镜像）。

1. **后端基建搭建 (FastAPI)**
   - 在 `backend/` 目录下初始化运行环境 (`requirements.txt` / `main.py`)，这部分通过容器接管执行。
   - 配置好 SQLAlchemy 并在 MySQL 容器中建立针对本系统的 `Movie`, `Review` (存评论), `Task` (存爬虫状态) 等基础模型 (Models)。
   - 执行一次数据库建表（使用 Alembic 或 SQLAlchemy 的 Base.metadata.create_all）。
   - 编写几个极简的 API 接口壳子，返回 `API_SPEC.md` 里定义的 JSON 长相结构，数据全填假值（Mock）。

2. **前端基建与全量 UI 铺设 (Vue 3)**
   - 在 `frontend/` 目录下 `npm create vue@latest`，并安装 `element-plus`, `vue-router`, `axios`, `echarts`, `echarts-wordcloud`。
   - **🔴 全局样式覆写**：在 `src/assets/variables.scss` 或基础 CSS 中，严格写死主色调 `#4480F7`，并大面积剥夺 element-plus 默认的 `border`，全部强制改为由于 `box-shadow` 呈现的 $12px-16px$ 大圆角卡片。
   - **路由与页面开发**：
     - 建好 Sidebar 侧边栏和顶部导航器（Layout）。
     - 开发 `Login` 全屏毛玻璃页面。
     - 开发 `Dashboard` 数据看板（用四色卡片和空载的 Echarts 占个位）。
     - 开发 `Movies` 电影管理页（放个“新建爬取任务”按钮和一条假的包含查看评论与追加爬取的电影记录块）。
     - 开发 `NLP` 调度页面与 `Reports` 饼图/词云统计页面。

## ✅ 熔断与交付汇报
1. 请提供前端启动后各关键路由（如 `/movies`, `/dashboard`）在浏览器中跑通的静态完整页面截图。
2. 证明 MySQL 库、表已经依据模型正确创建。
3. 请将代码 Commit。
4. **人类 PM 联调指南**：提示 PM 如何安装 npm 依赖并运行前端项目以检阅您的静态 UI 设计细节。
