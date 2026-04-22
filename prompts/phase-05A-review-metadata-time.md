# Phase 05A Prompt：评论有用数落库与发布时间修复

## 1. 任务目标
在不破坏现有爬虫架构解耦边界的前提下，补齐评论“有用”信息采集，并修复当前评论时间只保留日期、不保留时分秒的问题。

本阶段是数据契约升级阶段，重点是打通：

1. 豆瓣短评 DOM 抓取
2. 爬虫清洗与去重
3. `reviews` 表结构扩展
4. 评论明细 API 返回
5. 前端“查看评论”抽屉展示

本阶段完成后，系统至少要做到：

1. 每条评论可看到 `useful_count`
2. 每条评论可看到完整评论时间
3. 保留旧兼容字段，避免当前调用链被一次性打断

---

## 2. 依赖上下文
开始编码前请阅读：

- `ARCHITECTURE.md`
  - 第 1 章节：顶层架构设计模式
  - 第 4 章节：核心数据流防腐边界规范
- `API_SPEC.md`
  - 第 3 章节：电影库与爬虫调度模块
  - 第 5 章节：分析报告与可视化
- `需求报告.md`
  - 第 3.1 章节：影评数据自动化采集与清洗流
- `工作流描述.md`
  - Phase N 闭环开发流程
- `前端页面设计.md`
  - 第 3.3 章节：电影库管理与爬虫调度页
- `前端UI风格报告.md`
  - 全局视觉规范

重点参考当前实现文件：

- `backend/app/workers/crawler/engine.py`
- `backend/app/services/spider_service.py`
- `backend/app/models/review.py`
- `backend/app/db/schema_sync.py`
- `backend/app/api/routes/movies.py`
- `backend/app/schemas/movies.py`
- `frontend/src/api/movies.js`
- `frontend/src/views/MoviesView.vue`
- `frontend/src/components/movies/ReviewDrawer.vue`
- `backend/tests/test_movies_spider_flow.py`
- `backend/tests/test_crawler_engine_behavior.py`

---

## 3. 执行第一步：Git 暂存
先执行 `git status`，确认当前工作区存在其他未提交改动。

要求：

1. 不要回滚其他人或其他阶段的修改。
2. 仅在本阶段涉及文件内工作。
3. 若遇到与当前任务直接冲突的未提交修改，先理解现状再兼容，禁止粗暴覆盖。

---

## 4. 当前问题判断
已知当前实现存在以下根因：

1. `backend/app/models/review.py` 只有 `publish_time: Date`，没有帮助度字段。
2. `backend/app/workers/crawler/engine.py` 虽然抓到了 `.comment-time` 文本，但 `_normalize_publish_date()` 只保留 `YYYY-MM-DD`。
3. `_clean_reviews()` 里又用 `pd.to_datetime(...).dt.date` 二次把完整时间压成了日期。
4. `/api/v1/movies/{id}/reviews` 只返回 `publish_time` 和 `crawled_at`，前端自然无法展示“有用数”和完整发布时间。

所以本阶段不能只改前端展示，必须从数据层补齐。

---

## 5. 执行边界
你必须遵守以下边界：

1. 不得把爬虫逻辑直接耦合进 FastAPI 路由。
2. 不得删除现有 `publish_time` 字段后让全链路直接崩掉。
3. 不得只在前端伪造“有用数”或“完整时间”。
4. 不得为了省事把完整时间仅保存在内存事件流里，必须可落库、可查询。
5. 接口返回必须继续保持统一响应包裹格式。
6. 前端样式必须遵守现有 dashboard 风格，不要回退为默认粗边框表格式。

---

## 6. 建议实现方案

### 任务 A：扩展评论存储结构
在 `reviews` 表中补齐以下字段，命名可微调，但语义必须完整：

1. `useful_count`：评论“有用”数量，整数，默认 `0`
2. `publish_datetime`：完整评论时间，`DATETIME`，可空
3. `publish_time_raw`：从豆瓣页面抓到的原始时间文本，字符串，可空

兼容要求：

1. 现有 `publish_time` 保留，继续表示“评论日期”
2. 若抓不到完整时间，可回退写入日期字段，但必须保留 `publish_time_raw`

同时更新：

- `backend/app/models/review.py`
- `backend/app/db/schema_sync.py`
- 任何涉及 ORM 初始化或测试建表的路径

### 任务 B：修复爬虫时间解析与有用数提取
修改 `backend/app/workers/crawler/engine.py`，要求：

1. 在评论 DOM 提取阶段拿到“有用”文本并解析出整数
2. 保留 `.comment-time` 的原始文本
3. 新增完整时间解析逻辑，而不是只抽取日期
4. 时间口径按豆瓣页面本地时间处理，默认视为 `Asia/Shanghai`
5. 若文本只包含日期，则 `publish_datetime` 可为空，但 `publish_time` 必须仍正确

建议：

1. 新增 `_normalize_publish_datetime()` 与 `_normalize_publish_date()` 分层函数
2. `publish_time_raw`、`publish_datetime`、`publish_time` 三者同时产出
3. Pandas 清洗阶段不要再把完整时间强制 `.dt.date`

### 任务 C：更新写库与去重逻辑
修改 `backend/app/services/spider_service.py`，要求：

1. 写库时把 `useful_count`、`publish_datetime`、`publish_time_raw` 一并落库
2. 去重逻辑要考虑完整时间字段的引入
3. 若历史数据没有完整时间，兼容旧数据去重

建议：

1. 维持当前“作者 + 内容 + 日期/时间 + 星级”的指纹思路
2. 优先使用完整时间生成指纹，缺失时回退日期

### 任务 D：扩展评论明细 API
修改 `/api/v1/movies/{id}/reviews` 返回结构，补齐：

1. `useful_count`
2. `publish_datetime`
3. `publish_time_raw`

保持兼容：

1. 继续返回 `publish_time`
2. 继续返回 `crawled_at`

### 任务 E：更新前端评论抽屉
修改：

- `frontend/src/api/movies.js`
- `frontend/src/views/MoviesView.vue`
- `frontend/src/components/movies/ReviewDrawer.vue`

要求：

1. 评论卡中显示 `有用 x`
2. 优先显示完整评论时间；若无则回退显示日期
3. 保留采集时间展示
4. 移动端布局不能挤爆

### 任务 F：补齐测试
至少补以下测试：

1. 爬虫解析“有用数”与完整时间
2. 评论 API 返回新增字段
3. 前端评论抽屉能渲染新增字段
4. 历史只有日期的评论数据仍能正常返回

---

## 7. 契约强校验
提交前逐项确认：

1. `publish_time` 兼容字段是否仍存在
2. 完整时间是否已经落库而不是只在爬虫中短暂存在
3. `useful_count` 是否从真实 DOM 解析获得
4. 评论 API 是否稳定返回新增字段
5. 评论抽屉是否已展示“有用数”和完整时间
6. 没有破坏现有电影列表和爬虫任务基本流程

---

## 8. 验证指令与预期
请自行完成并汇报以下验证：

### 后端
1. 与爬虫/电影评论相关的 pytest
2. 新增解析函数单测
3. 评论 API 流程测试

### 前端
1. 评论抽屉相关测试
2. 至少验证新增字段显示不会造成空白或布局错乱

### 手工验收
1. 新建一次爬虫任务或用测试数据模拟评论入库
2. 打开“查看评论”抽屉
3. 确认每条评论可看到“有用 x”
4. 确认评论时间显示为完整时间或正确回退

---

## 9. 熔断协议与交付
如果遇到以下情况，停止盲改并在交付说明中明确写出：

1. 豆瓣当前页面结构中没有稳定的“有用”选择器
2. 现有测试数据构造无法支撑完整时间字段
3. 当前 schema 同步方式不足以安全补齐新列

交付时请提供：

1. 变更文件清单
2. 新增字段说明
3. 时间修复口径说明
4. 测试结果摘要
5. 兼容性风险

---

## 10. 人类 PM 联调指南
请在交付说明中指导 PM：

1. 如何新建一次爬虫任务
2. 如何进入“查看评论”抽屉
3. 如何确认评论里已出现“有用数”
4. 如何确认完整评论时间已正确显示
5. 历史旧数据若没有完整时间，前端应该看到什么回退表现

