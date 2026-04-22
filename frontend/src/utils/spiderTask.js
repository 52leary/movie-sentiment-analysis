const ACTIVE_PHASES = new Set(["pending", "running"]);
const TERMINAL_PHASES = new Set(["finished", "failed", "cancelled"]);

function toNumber(value, fallback = 0) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : fallback;
}

function clampProgress(value) {
  return Math.max(0, Math.min(100, Math.round(value)));
}

export function mapSpiderTaskPhase(status) {
  const normalized = String(status || "pending").toLowerCase();
  if (normalized === "success") {
    return "finished";
  }
  if (normalized === "failure") {
    return "failed";
  }
  return normalized;
}

export function computeSpiderProgressPercent(targetCount, insertedCount, phase = "pending") {
  const safeTarget = Math.max(0, toNumber(targetCount, 0));
  const safeInserted = Math.max(0, toNumber(insertedCount, 0));
  if (safeTarget <= 0) {
    return phase === "finished" ? 100 : 0;
  }
  if (phase === "finished") {
    return 100;
  }
  return clampProgress((safeInserted / safeTarget) * 100);
}

export function buildSpiderTaskStatusText(taskLike) {
  const phase = mapSpiderTaskPhase(taskLike?.phase || taskLike?.status);
  const targetCount = Math.max(0, toNumber(taskLike?.targetCount ?? taskLike?.target_count, 0));
  const insertedCount = Math.max(
    0,
    toNumber(taskLike?.insertedCount ?? taskLike?.inserted_count ?? taskLike?.processed_reviews, 0)
  );
  const failedCount = Math.max(
    0,
    toNumber(taskLike?.failedCount ?? taskLike?.failed_count ?? taskLike?.failed_reviews, 0)
  );
  const resumed = Boolean(taskLike?.resumed);
  const recoveryMode = Boolean(taskLike?.recoveryMode ?? taskLike?.recovery_mode);

  let base = "任务处理中";
  if (phase === "pending" && resumed) {
    base = "等待恢复续爬";
  } else if (phase === "running" && recoveryMode) {
    base = "低速恢复中";
  } else if (phase === "running" && resumed) {
    base = "续爬抓取中";
  } else if (phase === "pending") {
    base = "等待执行";
  } else if (phase === "running") {
    base = "抓取中";
  } else if (phase === "finished") {
    base = "抓取完成";
  } else if (phase === "failed") {
    base = "抓取失败";
  } else if (phase === "cancelled") {
    base = "任务已取消";
  }

  const progress = targetCount > 0 ? `${insertedCount}/${targetCount}` : `${insertedCount}`;
  const failedText = failedCount > 0 ? `，失败页 ${failedCount}` : "";
  return `${base} ${progress}${failedText}`.trim();
}

export function normalizeSpiderTask(task) {
  if (!task) {
    return null;
  }

  const taskId = String(task.task_id || task.taskId || "");
  const status = String(task.status || task.phase || "pending").toLowerCase();
  const phase = mapSpiderTaskPhase(task.phase || status);
  const targetCount = Math.max(0, toNumber(task.target_count ?? task.targetCount, 0));
  const insertedCount = Math.max(
    0,
    toNumber(task.inserted_count ?? task.insertedCount ?? task.processed_reviews, 0)
  );
  const processedReviews = Math.max(0, toNumber(task.processed_reviews ?? task.processedReviews, insertedCount));
  const failedCount = Math.max(
    0,
    toNumber(task.failed_count ?? task.failedCount ?? task.failed_reviews, 0)
  );
  const failedPages = Math.max(0, toNumber(task.failed_pages ?? task.failedPages, failedCount));
  const updatedAt = task.updated_at || task.updatedAt || "";

  return {
    taskId,
    movieId: task.movie_id ?? task.movieId ?? null,
    status,
    phase,
    taskChannel: String(task.task_channel || task.taskChannel || ""),
    strategy: String(task.strategy || ""),
    message: String(task.message || ""),
    statusText: String(task.status_text || buildSpiderTaskStatusText(task)),
    targetCount,
    processedReviews,
    insertedCount,
    failedCount,
    failedPages,
    progressPercent: clampProgress(
      task.progress_percent ?? task.progressPercent ?? computeSpiderProgressPercent(targetCount, processedReviews, phase)
    ),
    nextStartOffset: Math.max(0, toNumber(task.next_start_offset ?? task.nextStartOffset, 0)),
    resumed: Boolean(task.resumed),
    recoveryMode: Boolean(task.recovery_mode ?? task.recoveryMode),
    mergedIntoExistingTask: Boolean(task.merged_into_existing_task ?? task.mergedIntoExistingTask),
    bucketProgress: Array.isArray(task.bucket_progress)
      ? task.bucket_progress.map((item) => ({
          code: String(item.code || ""),
          label: String(item.label || ""),
          requestedPages: Math.max(0, toNumber(item.requested_pages ?? item.requestedPages, 0)),
          finishedPages: Math.max(0, toNumber(item.finished_pages ?? item.finishedPages, 0))
        }))
      : [],
    updatedAt,
    startedAt: task.started_at || task.startedAt || "",
    finishedAt: task.finished_at || task.finishedAt || "",
    timestamp: task.timestamp || ""
  };
}

export function isSpiderTaskActive(task) {
  if (!task) {
    return false;
  }
  return ACTIVE_PHASES.has(mapSpiderTaskPhase(task.phase || task.status));
}

export function isSpiderTaskTerminal(task) {
  if (!task) {
    return false;
  }
  return TERMINAL_PHASES.has(mapSpiderTaskPhase(task.phase || task.status));
}

export function getSpiderTaskTone(task) {
  const phase = mapSpiderTaskPhase(task?.phase || task?.status);
  if (phase === "finished") {
    return "finished";
  }
  if (phase === "failed" || phase === "cancelled") {
    return "failed";
  }
  if (phase === "pending") {
    return "pending";
  }
  return "running";
}

export function getSpiderTaskPhaseLabel(task) {
  const phase = mapSpiderTaskPhase(task?.phase || task?.status);
  const labels = {
    pending: "等待中",
    running: "抓取中",
    finished: "已完成",
    failed: "失败",
    cancelled: "已取消"
  };
  return labels[phase] || "处理中";
}

export function formatSpiderTaskTime(value) {
  const text = String(value || "").trim();
  if (!text) {
    return "";
  }
  return text.replace("T", " ").replace("Z", "");
}
