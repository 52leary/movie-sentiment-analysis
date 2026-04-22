import { flushPromises, mount } from "@vue/test-utils";

import MoviesView from "@/views/MoviesView.vue";

const apiMocks = vi.hoisted(() => ({
  appendSpiderTask: vi.fn(),
  buildGuestSpiderEventStreamUrl: vi.fn((taskId) => `/guest-events/${taskId}`),
  buildMoviePosterUrl: vi.fn(() => "/poster"),
  buildSpiderEventStreamUrl: vi.fn((taskId) => `/events/${taskId}`),
  createGuestSpiderTask: vi.fn(),
  createSpiderTask: vi.fn(),
  deleteMovie: vi.fn(),
  fetchGuestSpiderTaskStatus: vi.fn(),
  fetchMovieReviews: vi.fn(),
  fetchMovies: vi.fn(),
  fetchSpiderAuthSession: vi.fn(),
  fetchSpiderAuthStatus: vi.fn(),
  fetchSpiderTaskStatus: vi.fn(),
  startSpiderAuthSession: vi.fn()
}));

const messageMocks = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
  warning: vi.fn()
}));

vi.mock("element-plus", () => ({
  ElMessage: messageMocks,
  ElMessageBox: {
    confirm: vi.fn(async () => true)
  }
}));

vi.mock("@/api/movies", () => ({
  appendSpiderTask: apiMocks.appendSpiderTask,
  buildGuestSpiderEventStreamUrl: apiMocks.buildGuestSpiderEventStreamUrl,
  buildMoviePosterUrl: apiMocks.buildMoviePosterUrl,
  buildSpiderEventStreamUrl: apiMocks.buildSpiderEventStreamUrl,
  createGuestSpiderTask: apiMocks.createGuestSpiderTask,
  createSpiderTask: apiMocks.createSpiderTask,
  deleteMovie: apiMocks.deleteMovie,
  fetchGuestSpiderTaskStatus: apiMocks.fetchGuestSpiderTaskStatus,
  fetchMovieReviews: apiMocks.fetchMovieReviews,
  fetchMovies: apiMocks.fetchMovies,
  fetchSpiderAuthSession: apiMocks.fetchSpiderAuthSession,
  fetchSpiderAuthStatus: apiMocks.fetchSpiderAuthStatus,
  fetchSpiderTaskStatus: apiMocks.fetchSpiderTaskStatus,
  startSpiderAuthSession: apiMocks.startSpiderAuthSession
}));

class MockEventSource {
  static instances = [];

  constructor(url) {
    this.url = url;
    this.listeners = {};
    this.closed = false;
    this.onerror = null;
    MockEventSource.instances.push(this);
  }

  addEventListener(name, handler) {
    this.listeners[name] = handler;
  }

  emit(name, payload) {
    this.listeners[name]?.({ data: JSON.stringify(payload) });
  }

  fail() {
    this.onerror?.();
  }

  close() {
    this.closed = true;
  }
}

const stubs = {
  "el-button": {
    template: "<button @click=\"$emit('click')\"><slot /></button>"
  },
  MovieCard: {
    props: ["movie"],
    template: `
      <div class="movie-card-stub">
        <span class="movie-task-text">{{ movie.activeTask?.statusText }}</span>
        <button class="open-reviews" @click="$emit('view-reviews', movie.id)">reviews</button>
        <button class="append-task" @click="$emit('append-task', movie)">append</button>
      </div>
    `
  },
  TaskDialog: {
    props: ["mode", "movie"],
    template:
      "<div><button class='submit-append' @click=\"$emit('submit', { mode: 'append', movieId: 1, fetchCount: 80 })\">submit-append</button></div>"
  },
  GuestTaskDialog: {
    template:
      "<div><button class='submit-guest' @click=\"$emit('submit', { targetUrl: 'https://movie.douban.com/subject/1292052/' })\">submit-guest</button></div>"
  },
  GuestSpiderTaskPanel: {
    props: ["task"],
    template: "<div class='guest-task-text'>{{ task?.statusText }}</div>"
  },
  SpiderAuthDialog: {
    props: ["statusPhase", "statusText", "qrcodeData"],
    template: "<div class='auth-dialog-stub'>{{ statusPhase }}|{{ statusText }}|{{ qrcodeData }}</div>"
  },
  ReviewDrawer: {
    props: ["reviews", "task"],
    template: `
      <div>
        <span class="review-snapshot">{{ reviews[0]?.usefulCount }}|{{ reviews[0]?.publishDatetime }}|{{ reviews[0]?.publishTimeRaw }}</span>
        <span class="review-task-text">{{ task?.statusText }}</span>
        <button class='next-page' @click="$emit('change-page', 2)">next</button>
      </div>
    `
  }
};

describe("movies view", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    MockEventSource.instances = [];
    global.EventSource = MockEventSource;
    window.localStorage.clear();

    apiMocks.fetchMovies.mockResolvedValue({
      items: [
        {
          id: 1,
          title: "测试电影",
          douban_id: "1292052",
          review_count: 20,
          spider_status: "idle",
          poster_url: "",
          rating: 9.0,
          last_crawled_at: null,
          active_task: null,
          active_guest_task: null
        }
      ]
    });
    apiMocks.fetchMovieReviews.mockResolvedValue({
      items: [
        {
          id: 101,
          author: "抽屉用户",
          content: "这是一条评论",
          rating_stars: 5,
          useful_count: 12,
          publish_time: "2024-01-01",
          publish_datetime: "2024-01-01T08:09:10",
          publish_time_raw: "2024-01-01 08:09:10",
          crawled_at: "2026-04-05T14:30:00"
        }
      ],
      pagination: {
        page: 1,
        size: 20,
        total: 0,
        total_pages: 0
      }
    });
    apiMocks.fetchSpiderAuthStatus.mockResolvedValue({
      status: "AUTHORIZED",
      message: "豆瓣登录态有效。",
      qrcode: "",
      cookie_ready: true
    });
    apiMocks.fetchSpiderAuthSession.mockResolvedValue({
      session_id: "auth-session-1",
      status: "WAITING_SCAN",
      message: "等待扫码确认。",
      qrcode: "data:image/png;base64,ZmFrZQ==",
      cookie_ready: false
    });
    apiMocks.startSpiderAuthSession.mockResolvedValue({
      session_id: "auth-session-1",
      status: "QRCODE_READY",
      message: "二维码已就绪，请扫码。",
      qrcode: "data:image/png;base64,ZmFrZQ==",
      cookie_ready: false
    });
    apiMocks.appendSpiderTask.mockResolvedValue({
      task_id: "append-task-id",
      status: "pending",
      phase: "pending",
      movie_id: 1,
      target_count: 80,
      inserted_count: 0,
      failed_count: 0,
      progress_percent: 0,
      status_text: "等待执行 0/80",
      merged_into_existing_task: false,
      resumed: false,
      recovery_mode: false,
      message: "任务已创建，等待执行",
      updated_at: "2026-04-05T15:30:00"
    });
    apiMocks.createSpiderTask.mockResolvedValue({
      task_id: "create-task-id",
      status: "pending",
      merged_into_existing_task: false
    });
    apiMocks.createGuestSpiderTask.mockResolvedValue({
      task_id: "guest-task-id",
      status: "pending",
      phase: "pending",
      movie_id: 1,
      task_channel: "guest_tunnel",
      target_count: 300,
      processed_reviews: 0,
      inserted_count: 0,
      failed_pages: 0,
      progress_percent: 0,
      status_text: "免登录等待执行 0/300",
      bucket_progress: [
        { code: "h", label: "好评", requested_pages: 5, finished_pages: 0 },
        { code: "m", label: "一般", requested_pages: 5, finished_pages: 0 },
        { code: "l", label: "差评", requested_pages: 5, finished_pages: 0 }
      ],
      message: "免登录任务已创建，等待执行",
      updated_at: "2026-04-05T16:30:00"
    });
    apiMocks.fetchSpiderTaskStatus.mockResolvedValue({
      task_id: "append-task-id",
      status: "running",
      phase: "running",
      movie_id: 1,
      target_count: 80,
      inserted_count: 20,
      failed_count: 1,
      progress_percent: 25,
      status_text: "抓取中 20/80，失败页 1",
      merged_into_existing_task: false,
      resumed: false,
      recovery_mode: false,
      message: "正在抓取评论",
      updated_at: "2026-04-05T15:31:00"
    });
    apiMocks.fetchGuestSpiderTaskStatus.mockResolvedValue({
      task_id: "guest-task-id",
      status: "running",
      phase: "running",
      movie_id: 1,
      task_channel: "guest_tunnel",
      target_count: 300,
      processed_reviews: 120,
      inserted_count: 118,
      failed_pages: 1,
      progress_percent: 40,
      status_text: "免登录抓取中 120/300，失败页 1",
      bucket_progress: [
        { code: "h", label: "好评", requested_pages: 5, finished_pages: 5 },
        { code: "m", label: "一般", requested_pages: 5, finished_pages: 1 },
        { code: "l", label: "差评", requested_pages: 5, finished_pages: 0 }
      ],
      message: "正在抓取免登录评论",
      updated_at: "2026-04-05T16:31:00"
    });
  });

  it("uses append api when auth status is valid and shows a task card immediately", async () => {
    const wrapper = mount(MoviesView, {
      global: { stubs }
    });

    await flushPromises();
    await wrapper.get(".submit-append").trigger("click");
    await flushPromises();

    expect(apiMocks.fetchSpiderAuthStatus).toHaveBeenCalled();
    expect(apiMocks.appendSpiderTask).toHaveBeenCalledWith(1, { fetch_count: 80 });
    expect(apiMocks.createSpiderTask).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("当前爬取任务");
    expect(wrapper.text()).toContain("等待执行 0/80");
    expect(window.localStorage.getItem("movies.activeSpiderTask")).toContain("append-task-id");
  });

  it("restores the recent task after refresh and keeps movie progress visible", async () => {
    window.localStorage.setItem(
      "movies.activeSpiderTask",
      JSON.stringify({ taskId: "append-task-id", movieId: 1, updatedAt: "2026-04-05T15:31:00" })
    );
    apiMocks.fetchMovies.mockResolvedValue({
      items: [
        {
          id: 1,
          title: "测试电影",
          douban_id: "1292052",
          review_count: 20,
          spider_status: "running",
          poster_url: "",
          rating: 9.0,
          last_crawled_at: null,
          active_guest_task: null,
          active_task: {
            task_id: "append-task-id",
            status: "running",
            phase: "running",
            movie_id: 1,
            target_count: 80,
            inserted_count: 20,
            failed_count: 1,
            progress_percent: 25,
            status_text: "抓取中 20/80，失败页 1",
            merged_into_existing_task: false,
            resumed: false,
            recovery_mode: false,
            message: "正在抓取评论",
            updated_at: "2026-04-05T15:31:00"
          }
        }
      ]
    });

    const wrapper = mount(MoviesView, {
      global: { stubs }
    });

    await flushPromises();

    expect(wrapper.find(".current-task-card").exists()).toBe(true);
    expect(wrapper.find(".movie-task-text").text()).toContain("抓取中 20/80");
    expect(apiMocks.buildSpiderEventStreamUrl).toHaveBeenCalledWith("append-task-id");
    expect(MockEventSource.instances[0]?.url).toBe("/events/append-task-id");
  });

  it("falls back to polling when the sse stream disconnects", async () => {
    const wrapper = mount(MoviesView, {
      global: { stubs }
    });

    await flushPromises();
    await wrapper.get(".submit-append").trigger("click");
    await flushPromises();

    expect(MockEventSource.instances).toHaveLength(1);

    MockEventSource.instances[0].fail();
    await flushPromises();

    expect(apiMocks.fetchSpiderTaskStatus).toHaveBeenCalledWith("append-task-id");
    expect(wrapper.text()).toContain("轮询兜底");
  });

  it("loads paginated reviews and surfaces the current movie task in drawer", async () => {
    apiMocks.fetchMovies.mockResolvedValue({
      items: [
        {
          id: 1,
          title: "测试电影",
          douban_id: "1292052",
          review_count: 20,
          spider_status: "running",
          poster_url: "",
          rating: 9.0,
          last_crawled_at: null,
          active_guest_task: null,
          active_task: {
            task_id: "append-task-id",
            status: "running",
            phase: "running",
            movie_id: 1,
            target_count: 80,
            inserted_count: 20,
            failed_count: 0,
            progress_percent: 25,
            status_text: "抓取中 20/80",
            merged_into_existing_task: false,
            resumed: false,
            recovery_mode: false,
            message: "正在抓取评论",
            updated_at: "2026-04-05T15:31:00"
          }
        }
      ]
    });

    const wrapper = mount(MoviesView, {
      global: { stubs }
    });

    await flushPromises();
    await wrapper.get(".open-reviews").trigger("click");
    await flushPromises();
    await wrapper.get(".next-page").trigger("click");
    await flushPromises();

    expect(apiMocks.fetchMovieReviews).toHaveBeenNthCalledWith(1, 1, 1, 20);
    expect(apiMocks.fetchMovieReviews).toHaveBeenNthCalledWith(2, 1, 2, 20);
    expect(wrapper.find(".review-snapshot").text()).toContain("12|2024-01-01T08:09:10|2024-01-01 08:09:10");
    expect(wrapper.find(".review-task-text").text()).toContain("抓取中 20/80");
  });

  it("shows the guest spider button and submits without auth validation", async () => {
    const wrapper = mount(MoviesView, {
      global: { stubs }
    });

    await flushPromises();

    expect(wrapper.text()).toContain("免登录爬取");

    await wrapper.get(".submit-guest").trigger("click");
    await flushPromises();

    expect(apiMocks.fetchSpiderAuthStatus).toHaveBeenCalledTimes(1);
    expect(apiMocks.createGuestSpiderTask).toHaveBeenCalledWith({
      target_url: "https://movie.douban.com/subject/1292052/"
    });
    expect(apiMocks.appendSpiderTask).not.toHaveBeenCalled();
    expect(wrapper.find(".guest-task-text").text()).toContain("0/300");
    expect(window.localStorage.getItem("movies.activeGuestSpiderTask")).toContain("guest-task-id");
  });

  it("restores guest task tracking after refresh", async () => {
    window.localStorage.setItem(
      "movies.activeGuestSpiderTask",
      JSON.stringify({ taskId: "guest-task-id", movieId: 1, updatedAt: "2026-04-05T16:31:00" })
    );
    apiMocks.fetchMovies.mockResolvedValue({
      items: [
        {
          id: 1,
          title: "测试电影",
          douban_id: "1292052",
          review_count: 20,
          spider_status: "idle",
          poster_url: "",
          rating: 9.0,
          last_crawled_at: null,
          active_task: null,
          active_guest_task: {
            task_id: "guest-task-id",
            status: "running",
            phase: "running",
            movie_id: 1,
            task_channel: "guest_tunnel",
            target_count: 300,
            processed_reviews: 120,
            inserted_count: 118,
            failed_pages: 1,
            progress_percent: 40,
            status_text: "免登录抓取中 120/300，失败页 1",
            bucket_progress: [
              { code: "h", label: "好评", requested_pages: 5, finished_pages: 5 },
              { code: "m", label: "一般", requested_pages: 5, finished_pages: 1 },
              { code: "l", label: "差评", requested_pages: 5, finished_pages: 0 }
            ],
            message: "正在抓取免登录评论",
            updated_at: "2026-04-05T16:31:00"
          }
        }
      ]
    });

    const wrapper = mount(MoviesView, {
      global: { stubs }
    });

    await flushPromises();

    expect(wrapper.find(".guest-task-text").text()).toContain("118/300");
    expect(apiMocks.buildGuestSpiderEventStreamUrl).toHaveBeenCalledWith("guest-task-id");
    expect(MockEventSource.instances[0]?.url).toBe("/guest-events/guest-task-id");
  });
});
