# Phase 05C Prompt：引入“有用数”加权的情感评分与代表评论

## 1. 任务目标
在保留当前 `nlp_score` 原始模型语义的前提下，把评论“有用数”纳入业务评分与报表口径，让系统在 NLP 模块和可视化模块中能够体现高价值评论的权重。

本阶段重点解决：

1. 情感分析模块评分不参考评论帮助度
2. 报表综合评分没有体现“被认为有用的评论”权重
3. 正向/负向代表评论没有把“有用数”作为重要排序因子

本阶段完成后，系统至少要做到：

1. 每条评论保留原始 `nlp_score`
2. 同时提供帮助度加权后的业务评分或权重
3. 报表综合评分与代表评论都能体现 `useful_count`

---

## 2. 依赖上下文
开始编码前请阅读：

- `ARCHITECTURE.md`
  - 第 1 章节：顶层架构设计模式
  - 第 4 章节：核心数据流防腐边界规范
- `API_SPEC.md`
  - 第 4 章节：NLP 模块
  - 第 5 章节：报告与可视化
- `需求报告.md`
  - 第 3.2 章节：文本情感倾向分析与挖掘流
  - 第 3.4 章节：口碑结果可视化呈现流
- `前端页面设计.md`
  - 第 3.4 章节：NLP 情感分析管控页
  - 第 3.5 章节：电影口碑可视化分析报告

重点参考当前实现文件：

- `backend/app/services/nlp_results_service.py`
- `backend/app/services/nlp_progress_service.py`
- `backend/app/workers/nlp/tasks.py`
- `backend/app/api/routes/nlp.py`
- `backend/app/api/routes/reports.py`
- `backend/app/models/review.py`
- `frontend/src/views/NlpView.vue`
- `frontend/src/components/nlp/NlpResultsDrawer.vue`
- `frontend/src/views/ReportsView.vue`
- `frontend/src/components/reports/RepresentativeReviews.vue`
- `backend/tests/test_nlp_api.py`
- `backend/tests/test_mock_api.py`

注意：

1. 本阶段默认 Phase 05A 已提供 `useful_count`。
2. 若你发现 05A 尚未合并，请先兼容字段缺失情况并在交付中明确说明阻塞。

---

## 3. 执行第一步：Git 暂存
先执行 `git status`，不要覆盖现有未提交修改，仅在本阶段相关文件范围内工作。

---

## 4. 当前问题判断
当前实现的核心缺口：

1. `nlp_score` 只表达模型原始情感分数，不包含评论帮助度。
2. `nlp_results_service.py` 的代表评论选择只看 `nlp_score` 与 `nlp_confidence`。
3. 报表综合分和分布聚合没有任何帮助度加权口径。
4. 前端代表评论卡也没有展示 `useful_count`。

因此，本阶段不应直接篡改 `nlp_score` 的原始语义，而应新增一层“帮助度加权业务口径”。

---

## 5. 执行边界
你必须遵守以下边界：

1. 不得把 `useful_count` 直接覆盖进 `nlp_score`，导致原始模型输出语义丢失。
2. 不得让单条超高有用评论无限放大，必须做权重裁剪或对数压缩。
3. 不得只改报表页文案，而不改后端聚合口径。
4. 不得让前后端各自发明不同权重算法，聚合逻辑必须由后端统一。
5. 接口必须继续维持统一响应包裹格式。

---

## 6. 建议实现方案

### 任务 A：定义帮助度加权口径
请在后端统一定义一套可解释、可裁剪的帮助度权重算法。

推荐方向：

1. `helpfulness_weight = 1 + min(log1p(useful_count), 3)`
2. 把原始 `nlp_score` 转为中心化值：`centered_score = nlp_score - 0.5`
3. 电影级加权分通过 `sum(centered_score * helpfulness_weight) / sum(helpfulness_weight)` 再映射回 `0~1`

要求：

1. 算法必须单调递增
2. 必须做裁剪，避免极端帮助度压死全部样本
3. 必须在代码中写明公式意图

### 任务 B：补充评论级派生字段
在结果 service 层或必要时在存储层补齐以下派生字段，命名可微调，但语义必须清晰：

1. `helpfulness_weight`
2. `weighted_sentiment_score` 或等价命名

要求：

1. `nlp_score` 继续保留原始语义
2. 派生字段在 NLP 结果接口和报表接口中可消费

### 任务 C：升级代表评论选择逻辑
修改 `backend/app/services/nlp_results_service.py`：

1. 正向代表评论不再只看最高 `nlp_score`
2. 负向代表评论不再只看最低 `nlp_score`
3. 排序中必须纳入 `useful_count` / `helpfulness_weight`
4. 返回结构中补齐 `useful_count`

建议：

1. 正向评论按“高分 + 高置信度 + 高帮助度”综合排序
2. 负向评论按“低分 + 高置信度 + 高帮助度”综合排序

### 任务 D：升级电影级报表口径
修改报表相关 service/route：

1. 增加帮助度加权后的综合评分
2. 若情感分布仍按评论条数统计，可保留原始分布；但综合评分必须引入帮助度加权
3. `overview` 结构中返回该加权结果

建议字段：

1. `weighted_average_score`
2. `weighted_positive_reviews` / `weighted_negative_reviews` 可选
3. `score_formula_version` 可选

### 任务 E：前端展示接管
修改：

- `frontend/src/views/NlpView.vue`
- `frontend/src/components/nlp/NlpResultsDrawer.vue`
- `frontend/src/views/ReportsView.vue`
- `frontend/src/components/reports/RepresentativeReviews.vue`

要求：

1. 评论结果列表或抽屉中可看到 `useful_count`
2. 报表页代表评论卡中展示“有用 x”
3. 若展示加权评分，要明确文案区分“模型分”和“综合分”

### 任务 F：补测试
至少补以下测试：

1. 权重算法单测
2. 帮助度越高，业务权重越高，但不会无限放大
3. 代表评论会因 `useful_count` 变化而改变
4. 报表总览返回加权评分
5. 前端代表评论能显示 `useful_count`

---

## 7. 契约强校验
提交前逐项确认：

1. 是否保留了原始 `nlp_score`
2. 是否新增了统一后端加权口径
3. 是否代表评论排序已参考 `useful_count`
4. 是否报表综合评分已体现帮助度权重
5. 是否前端已显示 `useful_count` 与加权结果

---

## 8. 验证指令与预期
请完成并汇报以下验证：

### 后端
1. NLP 结果接口测试
2. 报表总览接口测试
3. 权重算法单测

### 前端
1. 报表页和 NLP 结果抽屉相关测试

### 手工验收
1. 准备至少两条同极性但 `useful_count` 差异明显的评论
2. 确认代表评论选择结果会体现帮助度差异
3. 确认报表综合评分不再只是简单平均
4. 确认界面能看到“有用 x”

---

## 9. 熔断协议与交付
若遇到以下情况，请停止盲改并说明：

1. Phase 05A 未落地，`useful_count` 尚不可用
2. 现有接口结构不足以兼容新增派生字段
3. 加权口径会与现有测试或页面语义直接冲突，需要架构裁决

交付时请提供：

1. 变更文件清单
2. 加权公式说明
3. 代表评论排序说明
4. 测试结果摘要
5. 风险与后续建议

---

## 10. 人类 PM 联调指南
请在交付说明中指导 PM：

1. 如何在 NLP 页面查看评论帮助度相关字段
2. 如何在报表页确认代表评论已体现“有用数”
3. 如何理解“模型分”和“加权综合分”的区别
4. 哪些指标仍是原始条数统计，哪些已经引入帮助度权重

