# Phase 02B Prompt：免登录代理爬虫独立链路开发

## 1. 任务目标
在不破坏当前扫码登录爬虫方案的前提下，为 `/movies` 页面新增一条**完全独立**的“免登录爬取”能力。

该能力的目标非常明确：

1. 在当前爬虫页面增加一个新入口“免登录爬取”
2. 使用“隧道代理 + Playwright + 免登录访问”的方式抓取豆瓣电影短评
3. 固定抓取三档评论桶：
   - 好评 `percent_type=h`
   - 一般 `percent_type=m`
   - 差评 `percent_type=l`
4. 每档抓 `5` 页，每页 `20` 条
5. 单次任务固定目标总数 `300` 条
6. 整条链路与现有“人工扫码验证 / Cookie 登录态 / 原 spider_service”完全分离

本轮不是对旧方案打补丁，而是新增一条独立子链路。你的工作必须围绕“新增 guest_tunnel 方案而不伤旧链路”展开。

---

## 2. 依赖上下文
开始编码前，必须先阅读以下文件，并以这些文档为唯一高优先级约束。

### 架构与契约
- `ARCHITECTURE.md`
  - 重点阅读第 `3.3` 节“新增独立免登录爬虫子域 (Guest Tunnel Spider)”
  - 第 `4` 节核心数据流防腐边界规范
- `API_SPEC.md`
  - 第 `0` 节统一响应格式
  - 第 `3.6 ~ 3.9` 节新增的 guest spider 契约
- `docs/免登录代理爬虫架构设计.md`
  - 全文，作为本轮实现蓝图
- `前端页面设计.md`
  - 第 `3.3` 节电影库管理与爬虫调度页新增的“免登录任务逻辑”和“双任务进度卡片”
- `前端UI风格报告.md`
  - 保持当前后台风格，不得退回默认组件样式
- `工作流描述.md`
  - 严格遵守 Agent A / Agent B 边界与防腐规则

### 当前代码重点文件
- `backend/app/api/routes/spider.py`
- `backend/app/api/routes/movies.py`
- `backend/app/services/spider_service.py`
- `backend/app/workers/crawler/engine.py`
- `backend/app/models/movie.py`
- `backend/app/models/review.py`
- `backend/app/models/task.py`
- `backend/app/schemas/movies.py`
- `backend/app/core/config.py`
- `backend/app/db/schema_sync.py`
- `backend/tests/test_movies_spider_flow.py`
- `backend/tests/test_crawler_engine_behavior.py`
- `frontend/src/views/MoviesView.vue`
- `frontend/src/components/movies/TaskDialog.vue`
- `frontend/src/components/movies/SpiderTaskProgressPanel.vue`
- `frontend/src/api/movies.js`
- `frontend/src/tests/movies-api.spec.js`
- `frontend/src/tests/movies-view.spec.js`

### 额外配置上下文
- `.env.example`
  - 已新增 `GUEST_SPIDER_*` 配置占位项

### 人类 PM 已提供的本地联调代理信息
以下代理信息已由人类 PM 提供，开发时必须完成“代码接线 + 本地运行配置落地”：

```text
CRAWLER_USE_PLAYWRIGHT=true
CRAWLER_PROXY_SERVER=http://s549.kdltpspro.com:15818
CRAWLER_PROXY_USERNAME=t17552515633430
CRAWLER_PROXY_PASSWORD=vju4gimm
```

注意：
- 这组值是本地联调使用的真实凭据
- 你必须让代码能够实际读取并使用这组代理配置
- 但**不得**把该真实账号密码回写到受版本控制的 `.env.example`、前端代码或公开文档中
- 推荐写入本地未跟踪 `.env`、Docker Compose 覆盖文件或运行时环境变量

---

## 3. 执行第一步：Git 暂存
先检查当前工作区状态，但不要回滚任何你未创建的改动。当前仓库可能已存在与本任务无关的脏文件，你必须只在本任务影响范围内工作。

---

## 4. 执行边界
本轮必须严格遵守以下边界。

1. 不得破坏现有扫码登录爬虫链路的接口语义与运行逻辑。
2. 不得把“免登录代理方案”通过 `if guest_mode` 这种分支继续塞进现有 `SpiderService` 主流程。
3. 不得让免登录任务依赖 `/api/v1/spider/auth/*`、二维码、Cookie 文件或 `ensure_auth_ready()`。
4. 不得在前端提交免登录任务前触发“人工扫码验证”弹窗。
5. 不得把真实代理账号、密码硬编码到仓库或前端代码。
6. 不得污染原扫码方案的 `movies.next_comment_start` 续爬游标。
7. 不得为了复用而耦合两套状态机；如需复用，只允许复用纯解析工具、纯清洗函数。
8. 不得引入与本轮无关的大范围重构，例如把整套 spider 基础设施改成 Celery 或重写数据库层。
9. 所有新接口必须继续遵守统一响应包裹格式 `{ code, message, data }`。
10. 前端新增 UI 必须延续当前页面设计语言，保持玻璃拟态、圆角、留白与无硬边框风格。

---

## 5. 已确认的设计方案

### 5.1 方案命名与职责拆分
你必须新增一条独立的 guest spider 链路，推荐按下列结构落地：

#### 后端
- `backend/app/api/routes/spider_guest.py`
- `backend/app/services/guest_spider_service.py`
- `backend/app/workers/crawler/guest_engine.py`

#### 前端
- `frontend/src/components/movies/GuestTaskDialog.vue`
- `frontend/src/components/movies/GuestSpiderTaskPanel.vue`

说明：
- 不要求文件名绝对一致，但必须体现出这是一套独立链路
- 不要把 guest 方案继续揉进 `TaskDialog.vue` 或 `SpiderTaskProgressPanel.vue` 中造成混乱，除非你能证明这样做仍能保持清晰边界且测试不变复杂

### 5.2 固定抓取策略
本轮不做动态配置，统一锁死为：

1. 评论桶：
   - `h`
   - `m`
   - `l`
2. 每桶页数：`5`
3. 每页大小：`20`
4. 总目标：`300`
5. 偏移：
   - `0`
   - `20`
   - `40`
   - `60`
   - `80`

评论页 URL 建议为：

```text
https://movie.douban.com/subject/{douban_id}/comments?start={offset}&limit=20&status=P&sort=new_score&percent_type={bucket}
```

### 5.3 配置来源
代理配置必须从环境变量读取，使用已约定的独立配置键：

- `GUEST_SPIDER_USE_PLAYWRIGHT`
- `GUEST_SPIDER_PROXY_SERVER`
- `GUEST_SPIDER_PROXY_USERNAME`
- `GUEST_SPIDER_PROXY_PASSWORD`
- `GUEST_SPIDER_PAGES_PER_BUCKET`
- `GUEST_SPIDER_PAGE_SIZE`

说明：
- 当前 `.env.example` 只有占位值
- 本地实际联调时，你必须主动完成真实代理配置的落地
- 人类 PM 已提供一组可用代理值，见上文“人类 PM 已提供的本地联调代理信息”
- 你不需要把真实凭据提交到仓库

### 5.3.1 本轮新增的配置实施要求
除了代码功能开发外，你还必须完成配置接入工作：

1. 在后端配置层补齐 guest spider 所需配置读取逻辑
2. 在 Playwright guest engine 中真正把代理参数传给浏览器或 context
3. 在本地开发环境中把人类 PM 提供的真实代理值配置到未跟踪的运行环境
4. 若项目当前通过 Docker Compose 启动，请同步确认容器内也能拿到这些环境变量
5. 交付时明确说明：
   - 代理配置最终放在什么本地位置
   - 代码是如何读取这些值的
   - 如何让 PM 在后续联调时复用相同配置

### 5.4 数据模型建议
优先选择以下两种方案之一：

#### 优先方案 A：新增独立任务表
新增 `guest_spider_tasks` 或等价模型，彻底隔离 guest 任务状态。

#### 兼容方案 B：扩展现有 tasks 表
如果当前 schema 同步机制下新增独立表成本过高，可扩展现有 `tasks` 表，至少新增：

- `task_channel`

其值至少区分：

- `auth_cookie`
- `guest_tunnel`

无论选哪种方案，都必须满足：

1. `/movies` 列表能够同时返回：
   - `active_task`
   - `active_guest_task`
2. 前端能区分当前显示的是哪一类任务

### 5.5 评论数据来源标记
免登录抓到的评论允许继续落到现有 `reviews` 表，供 NLP 和报表模块复用。

但必须保留来源追踪能力，优先新增：

- `crawler_source`
- `comment_bucket`

若本轮无法安全扩表，至少在实现层保留明确可追踪的元数据方案，并在交付中说明妥协点。

---

## 6. 执行步骤
请按以下顺序推进。

### 任务 A：先做免登录代理 POC
在正式改业务链路前，先确认代理抓取方案可行。

要求：

1. 新建独立 POC 逻辑，验证：
   - Playwright 能带代理启动
   - 能在免登录状态访问评论页
   - 能抓到 `h/m/l` 三类评论页中的至少一页数据
   - 能实际读取并使用人类 PM 提供的代理配置
2. 若 `percent_type` 页面结构与预期不符，先在本地调试确认真实 DOM 和 URL
3. 若代理接入失败或页面全部被 403/429/安全验证拦截，不要硬上主逻辑，先把 POC 跑通

交付要求：
- 在最终说明里写清 POC 是否跑通，以及遇到的真实限制

### 任务 B：新增 guest engine
基于 POC 抽象独立引擎。

最低要求：

1. 支持从电影 URL 中解析 `douban_id`
2. 生成固定 15 个评论页请求
3. 带代理创建 Playwright 上下文
4. 对评论页做抓取、解析、清洗
5. 返回统一结构：
   - `rows`
   - `target_count`
   - `processed_reviews`
   - `inserted_count`
   - `failed_pages`
   - `bucket_progress`
6. 默认低并发，建议从并发 `1` 或保守并发起步
7. 代理配置缺失时返回明确错误，而不是静默退化为无代理直连

### 任务 B1：完成本地代理配置接线
这项任务必须和引擎开发一起完成，不允许只写代码不接配置。

要求：

1. 完成 `backend/app/core/config.py` 或等价配置中心中的 guest spider 代理配置声明
2. 确保本地运行时可读取到人类 PM 提供的真实代理值
3. 若项目使用 Docker Compose，本地容器启动时也能读取到这些值
4. 不修改受版本控制文件中的真实密钥示例
5. 在交付说明中写清本地配置步骤

### 任务 C：新增 guest service 与路由
实现完整后端链路：

1. `POST /api/v1/spider/guest/tasks`
2. `GET /api/v1/spider/guest/tasks/{task_id}`
3. `GET /api/v1/spider/guest/tasks/{task_id}/events`

要求：

1. 新建任务时自动识别或创建电影基础信息
2. 不依赖现有 auth cookie 检查
3. SSE 事件名使用文档建议的 `guest_spider_update`，或同义但可清晰区分的事件名
4. 任务状态至少覆盖：
   - `pending`
   - `running`
   - `success`
   - `failed`
   - `cancelled`
5. 对外 phase 映射为：
   - `pending`
   - `running`
   - `finished`
   - `failed`
   - `cancelled`
6. 状态文本必须体现“免登录”方案，不得与旧任务文案混淆

### 任务 D：电影列表接口兼容升级
改造 `GET /api/v1/movies`：

1. 保持现有 `active_task` 字段语义不变
2. 新增 `active_guest_task`
3. 旧前端在未接入前不应被这个新增字段破坏

### 任务 E：前端页面新增独立入口
在 `/movies` 页面中新增“免登录爬取”按钮和独立弹窗。

要求：

1. 页面头部按钮现在应包括：
   - `新建爬取任务`
   - `人工扫码验证`
   - `免登录爬取`
2. 免登录弹窗只输入目标 URL
3. 弹窗中明确展示固定策略说明：
   - 三档评论桶
   - 各 5 页
   - 每页 20 条
   - 总计 300 条
4. 提交时调用新增的 guest 接口，不校验扫码状态

### 任务 F：前端进度展示与状态恢复
为免登录任务新增独立进度展示能力。

要求：

1. 新增独立进度卡片，不覆盖现有扫码任务卡片
2. 免登录任务应有独立本地缓存键，例如：
   - `movies.activeGuestSpiderTask`
3. 页面刷新后能恢复最近的免登录任务状态跟踪
4. 状态卡片应展示：
   - 当前状态
   - 已处理 / 目标数
   - 失败页数
   - 三个评论桶的页进度
   - 更新时间

### 任务 G：测试补齐
至少补以下测试。

#### 后端测试
1. 创建 guest 任务接口返回契约正确
2. guest 任务状态接口返回 `bucket_progress`
3. guest 任务事件流能推送终态
4. `/movies` 列表能同时返回 `active_task` 与 `active_guest_task`
5. guest engine 能构造 15 个固定页面请求
6. 评论写入后来源字段或来源信息可追溯
7. 配置缺失时 guest engine 或 service 会返回明确错误

#### 前端测试
1. `MoviesView` 新增“免登录爬取”按钮
2. 免登录弹窗不触发扫码校验
3. 点击免登录提交后调用的是新 guest 接口
4. 页面能展示独立 guest 任务进度
5. 页面刷新后能恢复 guest 任务追踪

---

## 7. 契约强校验
提交前逐项自检：

1. 是否保留了现有扫码方案原有语义与入口
2. 是否真正新增了一条独立 guest spider 链路，而不是在旧链路上加布尔分支
3. 是否免登录任务不会调用扫码认证相关接口或逻辑
4. 是否代理配置全部来自环境变量
5. 是否已完成本地真实代理配置落地，而不是只停留在占位代码
5. 是否电影列表已能同时承载两种活动任务
6. 是否前端新增了独立按钮、独立弹窗、独立进度卡片
7. 是否免登录任务的本地缓存键与旧任务完全分离
8. 是否测试覆盖了后端契约和前端交互
9. 是否没有把真实代理账号密码写入仓库

---

## 8. 验证指令与预期
完成后请至少执行并汇报：

### 后端
- guest spider 路由相关测试
- crawler guest engine 行为测试
- `/movies` 列表兼容性测试

### 前端
- `MoviesView` 相关测试
- guest API 调用测试
- guest 进度恢复测试

### 手工联调
至少覆盖以下路径：

1. 打开 `/movies`
2. 验证“免登录爬取”按钮可见
3. 确认本地运行环境已经加载真实代理配置
4. 打开弹窗并输入电影 URL
5. 提交后无需扫码即可创建任务
6. 页面展示独立 guest 任务进度
7. 任务完成后可在评论抽屉中查看新增评论
8. 原“人工扫码验证”和原任务创建链路仍然可正常使用

---

## 9. 熔断协议与交付
若你在实现过程中遇到以下问题，必须停止盲改，并在交付说明中明确标出：

1. `percent_type=h/m/l` 在实际页面中不可用或结构与预期完全不符
2. 隧道代理在当前环境下无法稳定建立 Playwright 会话
3. 评论来源字段扩展会明显破坏现有 NLP 或报表接口
4. 前端同时展示双任务卡片时，会造成当前任务恢复逻辑冲突
5. 使用现有 `tasks` 表无法在不污染旧任务语义的前提下表达 guest 任务

交付时请提供：

1. 变更文件清单
2. 新增 guest spider 相关接口清单
3. 任务模型设计选择说明
4. 代理配置接入说明与本地配置位置说明
5. 自动化测试结果摘要
6. 手工联调结果
7. 仍存在的风险与下一步建议

---

## 10. 人类 PM 联调指南
请在最终交付说明中指导 PM 按以下顺序联调：

1. 在 `.env` 中填入真实 `GUEST_SPIDER_PROXY_*` 配置
2. 启动前后端服务并进入 `/movies`
3. 确认页面同时存在“新建爬取任务”“人工扫码验证”“免登录爬取”
4. 不扫码，直接使用“免登录爬取”提交电影 URL
5. 观察 guest 任务是否正常开始与推进
6. 确认页面展示的是独立 guest 任务卡片，而不是原扫码任务卡片
7. 打开评论抽屉，确认新增评论已入库
8. 再测试原“人工扫码验证 + 新建爬取任务”链路，确认旧功能未被破坏
