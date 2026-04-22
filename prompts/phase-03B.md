# Phase 3B Prompt：NLP 主分析器升级为原生三分类模型

## 1. 任务目标
在不破坏当前系统整体架构的前提下，将现有电影口碑分析系统的 NLP 主分析器从“二分类 Transformer + 后处理补中性”升级为“原生三分类中文情感模型”，使系统能够稳定输出 `POSITIVE / NEUTRAL / NEGATIVE` 三类结果。

本次任务的核心不是推翻 `FastAPI + Celery + SQLAlchemy + Vue` 的系统边界，而是在保留现有异步任务链路、fallback 机制、结果入库结构和可视化消费接口基础上，完成 NLP 主模型升级、轻规则校正重构、模型配置与版本管理补齐，并为后续离线标注/微调链路预留入口。

---

## 2. 📚 依赖上下文
请在开始编码前，严格阅读并遵守以下上下文文件。

- `ARCHITECTURE.md`
  - 第 1 章节：顶层架构设计模式
  - 第 2 章节：全量技术栈契约
  - 第 4 章节：核心数据流防腐边界规范
- `API_SPEC.md`
  - 第 0 章节：全局统一响应格式
  - 第 3.4 章节：`/api/v1/movies/{id}/reviews` 评论明细契约
  - 第 4 章节：NLP 情感分析调度模块
  - 第 5 章节：分析报告与可视化契约
- `前端页面设计.md`
  - 第 3.4 章节：NLP 情感分析管控页设计
  - 第 3.5 章节：电影口碑可视化分析报告页设计
- `PROGRESS.md`
  - Phase 3：领域专属情感分析开发目标
  - Phase 4：可视化大屏与报表激活目标

同时重点参考以下当前实现文件：

- `backend/app/core/config.py`
- `backend/app/workers/nlp/tasks.py`
- `backend/app/workers/nlp/calibration.py`
- `backend/app/workers/nlp/analyzers/base.py`
- `backend/app/workers/nlp/analyzers/transformer_analyzer.py`
- `backend/app/workers/nlp/analyzers/snownlp_analyzer.py`
- `backend/app/workers/nlp/train_sentiment.py`
- `backend/app/services/nlp_service.py`
- `backend/app/services/nlp_results_service.py`
- `backend/app/services/nlp_progress_service.py`
- `backend/app/api/routes/nlp.py`
- `backend/app/api/routes/reports.py`
- `backend/tests/test_nlp_analyzer.py`
- `backend/tests/test_nlp_worker.py`
- `backend/tests/test_nlp_models.py`

---

## 3. 执行第一步：Git 暂存
先检查工作区状态，但不要回滚任何已有改动。仅在本任务涉及的文件范围内修改。不得覆盖用户已有脏改动。

---

## 4. 背景判断
当前系统的根因已经明确：

1. 当前主模型在 `config.py` 中是二分类模型，`NEUTRAL` 并不是模型天然输出，而是后处理补出来的。
2. 当前 `calibration.py` 承担了过重职责，规则层实际上在“造中性”或“吞中性”。
3. 当评论规模扩大到数百条时，中性会被压缩到极少量，这是当前模型路线的自然技术结果。
4. 因此，不能继续靠阈值微调或规则叠加修补；必须把主分析器替换为原生三分类模型。

---

## 5. 执行边界
你必须遵守以下边界：

1. 不得推翻现有 `FastAPI + Celery + SQLAlchemy Async + Redis` 的整体架构。
2. 不得把可视化逻辑或报表聚合逻辑塞进 NLP worker。
3. 不得继续依赖“二分类输出 + 规则补中性”作为主路线。
4. 本次任务重点是升级主分析器，不是重做整个 `/reports` 页面。
5. 必须保留 `SnowNLP` fallback，但其角色应降级为兜底方案，并在结果中明确标记来源。
6. 所有接口返回结构必须继续兼容现有统一响应包裹格式。
7. 已有的 `nlp_polarity`、`nlp_score`、`nlp_confidence`、`nlp_keywords`、`nlp_rule_hits`、`nlp_model_version`、`nlp_analyzed_at` 等结果字段应继续保留，除非有极强理由。
8. 若引入训练/评估脚本，必须与在线推理路径解耦，不能阻塞现有服务启动。
9. 不要引入 LLM 作为默认主链路。

---

## 6. 执行任务

### 任务 A：升级主模型配置
目标：让配置层明确支持原生三分类模型，而不是默认二分类。

要求：
1. 修改 `backend/app/core/config.py`
2. 将当前默认 `nlp_transformer_model_name` 替换为适合三分类的模型配置项，或至少让配置结构显式支持三分类模型
3. 如有必要，新增：
   - 模型标签映射配置
   - 模型类型标识
   - 模型版本字段
4. 明确保留 `device`、`batch_size` 等现有配置能力
5. 确保配置命名具有可扩展性，后续可平滑替换为自训练 checkpoint

### 任务 B：重构 Transformer 分析器为“三分类优先”
目标：`transformer_analyzer.py` 应以原生三分类为主，而不是兼容二分类的临时包装器。

要求：
1. 修改 `backend/app/workers/nlp/analyzers/transformer_analyzer.py`
2. 支持模型直接输出 `POSITIVE / NEUTRAL / NEGATIVE`
3. 标签映射逻辑要兼容常见三分类输出格式，但以三分类为主路径
4. 若模型输出不完整或格式异常，应有明确的降级或防御逻辑
5. `RawSentimentResult` 需要稳定返回：
   - `raw_polarity`
   - `raw_confidence`
   - `raw_probs`
6. 不得再把 `NEUTRAL` 当作“剩余概率”被动补出来，除非是异常兜底

### 任务 C：将 calibration.py 降级为“轻规则校正”
目标：`calibration.py` 不再承担“制造中性”的主职责，只做电影领域业务微调。

要求：
1. 修改 `backend/app/workers/nlp/calibration.py`
2. 保留以下类型的轻规则：
   - 电影语境修正
   - 星级辅助修正
   - 转折句轻量重排
   - 低置信度保护
3. 禁止再使用大幅度规则直接把结果从正/负硬改成中性，除非证据极强
4. 规则层的目标是“微调概率与解释结果”，不是替代模型分类
5. 校正后仍需输出：
   - `final_label`
   - `final_score`
   - `confidence`
   - `rule_hits`
   - `adjusted_probs`

### 任务 D：保留并弱化 SnowNLP fallback
目标：继续提供系统可用性兜底，但明确其不作为主判定来源。

要求：
1. 保留 `backend/app/workers/nlp/analyzers/snownlp_analyzer.py`
2. 在 `tasks.py` 的 analyzer 构建流程中继续支持 fallback
3. fallback 结果必须在 `nlp_model_version` 中可区分，例如：
   - `transformer:v2-3class`
   - `fallback:snownlp`
4. fallback 的结果仍需走统一的结果结构，避免前端/报表层分叉处理

### 任务 E：补齐训练与评估预留能力
目标：为后续“电影评论三分类微调”预留规范入口。

要求：
1. 在 `backend/app/workers/nlp/` 下评估是否新增以下文件：
   - `train_transformer.py`
   - `evaluate_transformer.py`
   - `training_data/README.md` 或示例数据说明
2. 如果新增脚本，不要求本次完成真实训练，但至少要：
   - 明确输入数据格式
   - 明确标签集合
   - 明确模型输出格式要求
3. 训练/评估能力必须是离线工具，不影响在线 worker 主流程

### 任务 F：保持可视化数据契约稳定
目标：确保三分类升级后，现有和后续可视化仍能直接消费结果。

要求：
1. 保持评论级结果继续提供：
   - `nlp_polarity`
   - `nlp_score`
   - `nlp_confidence`
   - `nlp_keywords`
   - `nlp_rule_hits`
   - `nlp_model_version`
   - `nlp_analyzed_at`
2. 确保电影级聚合仍可稳定产出：
   - 情感分布
   - 高频关键词
   - 词云数据
   - 代表性评论原料
3. 不得因为主模型升级而破坏 `nlp_results_service.py` 和 `reports.py` 的后续消费能力

### 任务 G：补测试
本次必须补足并更新测试，至少覆盖：

1. 三分类模型输出的映射逻辑
2. `NEUTRAL` 能作为模型原生输出进入系统
3. 校正规则只做轻量修正，不再承担硬造中性
4. fallback 到 `SnowNLP` 时仍能走统一结果结构
5. worker 写回的 `nlp_model_version` 能区分主模型与 fallback
6. 可视化依赖字段未被破坏
7. 配置层默认模型或配置结构已切换到三分类方向

---

## 7. 契约强校验
在提交前，你必须逐项确认：

1. 是否保留了现有异步任务链路，而不是把推理塞回同步接口
2. 是否主模型已经切换为“三分类优先”思路
3. 是否 `calibration.py` 已降级为轻规则校正
4. 是否 fallback 仍然存在且来源可区分
5. 是否结果结构仍能支撑词云、关键词、报表聚合
6. 是否没有破坏现有 `NlpView` 与 `NlpResultsDrawer` 的基本结果消费
7. 是否没有把中性继续作为“后处理残余值”硬补

---

## 8. 验证指令与预期
完成后请至少执行并汇报以下验证：

### 自动化验证
运行与 NLP 相关的测试，至少包括：
- `test_nlp_analyzer.py`
- `test_nlp_worker.py`
- `test_nlp_models.py`
- 任何新增的训练/评估配置测试

### 手工验证
至少完成以下场景：

1. 启动一次电影评论分析任务
2. 抽样检查结果接口，确认存在由模型直接输出并保留下来的 `NEUTRAL`
3. 确认中性不再只出现极少量边角样本
4. 确认 `nlp_keywords`、`rule_hits`、`model_version`、`confidence` 均仍正常返回
5. 确认 fallback 场景不会导致接口结构变化

### 结果判断
若你无法拿到真实模型文件做完整实跑，也至少要通过测试和模拟输出证明：
- analyzer 层已支持原生三分类
- worker 层与 service 层能完整接收三分类结果
- 规则层不会再吞掉大部分中性

---

## 9. 熔断协议与交付
遇到以下情况必须停止盲改，并在交付说明中明确指出：

1. 找不到可用的原生三分类中文模型，且现有环境无法加载替代方案
2. 当前数据库字段不足以表达必须新增的模型元信息
3. 三分类模型输出格式与现有 analyzer 设计差异过大，需要架构级重构
4. 缺少基础样本，无法验证中性类是否真实改善

交付时请提供：

1. 变更文件清单
2. 三分类迁移说明
3. 配置更新说明
4. 规则层职责调整说明
5. fallback 策略说明
6. 测试结果摘要
7. 风险与下一步建议

---

## 10. 人类 PM 联调指南
请在交付说明中指导 PM：

1. 如何确认系统当前使用的是三分类主模型而不是旧的二分类模型
2. 如何触发一次电影分析任务
3. 如何在结果接口中核验 `POSITIVE / NEUTRAL / NEGATIVE`
4. 如何确认词云、关键词、高频统计所需字段仍可用
5. 哪些问题仍需要下一步通过真实标注集微调来继续优化
