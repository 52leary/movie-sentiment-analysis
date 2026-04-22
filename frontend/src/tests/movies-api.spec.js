import { mount } from "@vue/test-utils";

import {
  appendSpiderTask,
  buildGuestSpiderEventStreamUrl,
  buildMoviePosterUrl,
  createGuestSpiderTask,
  fetchMovieReviews,
  fetchGuestSpiderTaskStatus,
  fetchSpiderAuthSession,
  fetchSpiderAuthStatus,
  fetchSpiderTaskStatus,
  startSpiderAuthSession
} from "@/api/movies";
import GuestTaskDialog from "@/components/movies/GuestTaskDialog.vue";
import ReviewDrawer from "@/components/movies/ReviewDrawer.vue";
import TaskDialog from "@/components/movies/TaskDialog.vue";

vi.mock("@/api/client", () => {
  const get = vi.fn(async (url, options = {}) => ({
    data: {
      data: {
        url,
        options
      }
    }
  }));
  const post = vi.fn(async (url, payload) => ({
    data: {
      data: {
        url,
        payload
      }
    }
  }));

  return {
    default: { get, post },
    buildApiAbsoluteUrl: (path) => `http://localhost:8000/api/v1${path}`
  };
});

const elementStubs = {
  "el-dialog": {
    template: "<div><slot /><slot name='footer' /></div>"
  },
  "el-form": {
    template: "<form><slot /></form>"
  },
  "el-form-item": {
    template: "<div><slot /></div>"
  },
  "el-input": {
    template: "<div class='el-input-stub' />"
  },
  "el-slider": {
    template: "<div class='el-slider-stub' />"
  },
  "el-button": {
    template: "<button @click=\"$emit('click')\"><slot /></button>"
  },
  "el-drawer": {
    template: "<div><slot /></div>"
  },
  "el-skeleton": {
    template: "<div class='el-skeleton-stub' />"
  },
  "el-empty": {
    template: "<div class='el-empty-stub' />"
  },
  "el-pagination": {
    template: "<button class='pager-next' @click=\"$emit('current-change', 2)\">next</button>"
  }
};

describe("movies api helpers", () => {
  it("builds poster proxy url", () => {
    const url = buildMoviePosterUrl(6, "2026-04-01T02:23:00");
    expect(url).toContain("/movies/6/poster");
    expect(url).toContain("v=2026-04-01T02%3A23%3A00");
  });

  it("calls append endpoint without URL payload", async () => {
    const result = await appendSpiderTask(12, { fetch_count: 80 });
    expect(result.url).toBe("/spider/movies/12/append");
    expect(result.payload).toEqual({ fetch_count: 80 });
  });

  it("requests paginated movie reviews", async () => {
    const result = await fetchMovieReviews(9, 2, 20);
    expect(result.url).toBe("/movies/9/reviews");
    expect(result.options.params).toEqual({ page: 2, size: 20, start_from_latest: 1 });
  });

  it("calls guest spider endpoints and builds guest events url", async () => {
    const createResult = await createGuestSpiderTask({
      target_url: "https://movie.douban.com/subject/1292052/"
    });
    const statusResult = await fetchGuestSpiderTaskStatus("guest-task-1");
    const eventUrl = buildGuestSpiderEventStreamUrl("guest-task-1");

    expect(createResult.url).toBe("/spider/guest/tasks");
    expect(createResult.payload).toEqual({
      target_url: "https://movie.douban.com/subject/1292052/"
    });
    expect(statusResult.url).toBe("/spider/guest/tasks/guest-task-1");
    expect(eventUrl).toBe("http://localhost:8000/api/v1/spider/guest/tasks/guest-task-1/events");
  });

  it("starts auth session and polls status from new endpoints", async () => {
    const startResult = await startSpiderAuthSession();
    const sessionResult = await fetchSpiderAuthSession("auth-1");
    const statusResult = await fetchSpiderAuthStatus();
    const taskResult = await fetchSpiderTaskStatus("task-1");

    expect(startResult.url).toBe("/spider/auth/session");
    expect(sessionResult.url).toBe("/spider/auth/session/auth-1");
    expect(statusResult.url).toBe("/spider/auth/status");
    expect(taskResult.url).toBe("/spider/tasks/task-1");
  });
});

describe("movie dialog and drawer", () => {
  it("hides url input in append mode", () => {
    const wrapper = mount(TaskDialog, {
      props: {
        modelValue: true,
        mode: "append",
        movie: {
          id: 1,
          title: "测试电影",
          doubanId: "1292052"
        }
      },
      global: { stubs: elementStubs }
    });

    expect(wrapper.text()).toContain("测试电影");
    expect(wrapper.find(".el-input-stub").exists()).toBe(false);
  });

  it("renders rating and timestamps and emits page change", async () => {
    const wrapper = mount(ReviewDrawer, {
      props: {
        modelValue: true,
        reviews: [
          {
            id: 1,
            author: "用户A",
            content: "评论正文",
            ratingStars: 5,
            usefulCount: 18,
            publishTime: "2024-01-01",
            publishDatetime: "2024-01-01T08:09:10",
            publishTimeRaw: "2024-01-01 08:09:10",
            crawledAt: "2026-04-05T14:30:00"
          }
        ],
        task: {
          taskId: "task-1",
          phase: "running",
          statusText: "抓取中 20/80",
          message: "正在抓取评论",
          targetCount: 80,
          insertedCount: 20,
          failedCount: 1,
          progressPercent: 25,
          resumed: true,
          recoveryMode: false,
          updatedAt: "2026-04-05T14:31:00"
        },
        pagination: {
          page: 1,
          size: 20,
          total: 30,
          total_pages: 2
        }
      },
      global: { stubs: elementStubs }
    });

    expect(wrapper.text()).toContain("5 星");
    expect(wrapper.text()).toContain("有用 18");
    expect(wrapper.text()).toContain("评论时间 2024-01-01 08:09:10");
    expect(wrapper.text()).toContain("采集时间 2026-04-05 14:30:00");
    expect(wrapper.text()).toContain("当前电影爬取进度");
    expect(wrapper.text()).toContain("抓取中 20/80");
    expect(wrapper.findAll(".pager-next")).toHaveLength(2);

    await wrapper.get(".pager-next").trigger("click");
    expect(wrapper.emitted("change-page")?.[0]).toEqual([2]);
  });

  it("renders guest task dialog with fixed strategy text", () => {
    const wrapper = mount(GuestTaskDialog, {
      props: {
        modelValue: true
      },
      global: { stubs: elementStubs }
    });

    expect(wrapper.text()).toContain("开始免登录抓取");
    expect(wrapper.text()).toContain("好评 / 一般 / 差评");
    expect(wrapper.text()).toContain("合计 300 条");
    expect(wrapper.find(".el-input-stub").exists()).toBe(true);
  });
});
