const ACTIVE_PHASES = new Set(["pending", "running"]);
const TERMINAL_PHASES = new Set(["finished", "failed", "cancelled"]);

function toNumber(value, fallback = 0) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : fallback;
}

function clampProgress(value) {
  return Math.max(0, Math.min(100, Math.round(value)));
}

export function mapNlpTaskPhase(status) {
  const normalized = String(status || "PENDING").trim().toUpperCase();
  if (normalized === "RUNNING" || normalized === "STARTED" || normalized === "PROCESSING") {
    return "running";
  }
  if (normalized === "FINISHED" || normalized === "SUCCESS") {
    return "finished";
  }
  if (normalized === "PENDING" || normalized === "QUEUED") {
    return "pending";
  }
  if (normalized === "CANCELLED") {
    return "cancelled";
  }
  if (normalized === "FAILURE" || normalized === "FAILED") {
    return "failed";
  }
  return "pending";
}

export function buildNlpTaskStatusText(taskLike) {
  const phase = mapNlpTaskPhase(taskLike?.phase || taskLike?.status);
  const queuedReviews = Math.max(0, toNumber(taskLike?.queued_reviews ?? taskLike?.queuedReviews, 0));
  const processedReviews = Math.max(
    0,
    toNumber(taskLike?.processed_reviews ?? taskLike?.processedReviews, 0)
  );
  const failedReviews = Math.max(0, toNumber(taskLike?.failed_reviews ?? taskLike?.failedReviews, 0));
  const completedReviews = processedReviews + failedReviews;
  const failedText = failedReviews > 0 ? `，失败 ${failedReviews}` : "";

  if (phase === "running") {
    return `分析中 ${completedReviews}/${queuedReviews}${failedText}`;
  }
  if (phase === "finished") {
    return `分析完成 ${completedReviews}/${queuedReviews}${failedText}`;
  }
  if (phase === "failed") {
    return `分析失败 ${completedReviews}/${queuedReviews}${failedText}`;
  }
  if (phase === "cancelled") {
    return `已取消 ${completedReviews}/${queuedReviews}${failedText}`;
  }
  return `等待分析 ${completedReviews}/${queuedReviews}${failedText}`;
}

export function normalizeNlpTask(task) {
  if (!task) {
    return null;
  }

  const queuedReviews = Math.max(0, toNumber(task.queued_reviews ?? task.queuedReviews, 0));
  const processedReviews = Math.max(0, toNumber(task.processed_reviews ?? task.processedReviews, 0));
  const failedReviews = Math.max(0, toNumber(task.failed_reviews ?? task.failedReviews, 0));
  const progressPercent = clampProgress(
    task.progress_percent ??
      task.progressPercent ??
      (queuedReviews > 0 ? ((processedReviews + failedReviews) / queuedReviews) * 100 : 0)
  );

  return {
    jobId: String(task.job_id || task.jobId || ""),
    movieId: task.movie_id ?? task.movieId ?? null,
    status: String(task.status || "PENDING").toUpperCase(),
    phase: mapNlpTaskPhase(task.phase || task.status),
    message: String(task.message || ""),
    queuedReviews,
    processedReviews,
    failedReviews,
    progressPercent,
    statusText: String(task.status_text || task.statusText || buildNlpTaskStatusText(task)),
    startedAt: task.started_at || task.startedAt || "",
    finishedAt: task.finished_at || task.finishedAt || "",
    updatedAt: task.updated_at || task.updatedAt || ""
  };
}

export function isNlpTaskActive(task) {
  if (!task) {
    return false;
  }
  return ACTIVE_PHASES.has(mapNlpTaskPhase(task.phase || task.status));
}

export function isNlpTaskTerminal(task) {
  if (!task) {
    return false;
  }
  return TERMINAL_PHASES.has(mapNlpTaskPhase(task.phase || task.status));
}

export function getNlpTaskTone(task) {
  const phase = mapNlpTaskPhase(task?.phase || task?.status);
  if (phase === "finished") {
    return "finished";
  }
  if (phase === "failed") {
    return "failed";
  }
  if (phase === "cancelled") {
    return "failed";
  }
  if (phase === "pending") {
    return "pending";
  }
  return "running";
}

export function getNlpTaskPhaseLabel(task) {
  const labels = {
    pending: "等待中",
    running: "分析中",
    finished: "已完成",
    failed: "失败",
    cancelled: "已取消"
  };
  return labels[mapNlpTaskPhase(task?.phase || task?.status)] || "处理中";
}

export function formatNlpTaskTime(value) {
  const text = String(value || "").trim();
  if (!text) {
    return "";
  }
  return text.replace("T", " ").replace("Z", "");
}
