import { shallowMount } from "@vue/test-utils";
import { vi } from "vitest";

import DashboardView from "@/views/DashboardView.vue";
import LoginView from "@/views/LoginView.vue";
import MoviesView from "@/views/MoviesView.vue";
import NlpView from "@/views/NlpView.vue";

vi.mock("vue-router", async () => {
  const actual = await vi.importActual("vue-router");
  return {
    ...actual,
    useRoute: () => ({ query: {} }),
    useRouter: () => ({
      replace: vi.fn(),
      push: vi.fn()
    })
  };
});

vi.mock("@/api/auth", () => ({
  login: vi.fn(async () => ({
    token: "mock-token",
    user: {
      id: 1,
      username: "admin",
      role: "admin"
    }
  })),
  logout: vi.fn(async () => ({ logged_out: true }))
}));

vi.mock("@/api/dashboard", () => ({
  fetchDashboardStats: vi.fn(async () => ({
    total_movies: 8,
    total_reviews: 120,
    analyzed_reviews: 80,
    pending_tasks: 2
  })),
  fetchDashboardTrend: vi.fn(async () => ({
    dates: ["2026-04-01", "2026-04-02"],
    series: [
      { name: "新增评价数", data: [10, 20] },
      { name: "新分析数", data: [8, 18] }
    ]
  })),
  fetchDashboardRecent: vi.fn(async () => ({
    items: []
  }))
}));

vi.mock("@/api/movies", () => ({
  appendSpiderTask: vi.fn(),
  buildMoviePosterUrl: vi.fn(() => "/poster"),
  buildSpiderEventStreamUrl: vi.fn(() => "/events"),
  createSpiderTask: vi.fn(),
  deleteMovie: vi.fn(),
  fetchMovieReviews: vi.fn(async () => ({ items: [], pagination: { page: 1, size: 20, total: 0, total_pages: 0 } })),
  fetchMovies: vi.fn(async () => ({ items: [] })),
  fetchSpiderAuthSession: vi.fn(async () => ({ status: "WAITING_SCAN", message: "等待扫码", qrcode: "" })),
  fetchSpiderAuthStatus: vi.fn(async () => ({ status: "AUTHORIZED", message: "已授权", qrcode: "" })),
  fetchSpiderTaskStatus: vi.fn(async () => null),
  startSpiderAuthSession: vi.fn(async () => ({ status: "QRCODE_READY", message: "二维码已就绪", qrcode: "" }))
}));

const elementStubs = {
  "el-form": { template: "<form><slot /></form>" },
  "el-form-item": { template: "<div><slot /></div>" },
  "el-input": { template: "<input />" },
  "el-button": { template: "<button><slot /></button>" },
  "el-alert": { template: "<div><slot /></div>" },
  "el-dialog": { template: "<div><slot /></div>" },
  "el-drawer": { template: "<div><slot /></div>" },
  "el-slider": { template: "<div />" },
  "el-tag": { template: "<span><slot /></span>" },
  "el-icon": { template: "<i><slot /></i>" },
  "el-progress": { template: "<div />" },
  "el-empty": { template: "<div><slot /></div>" },
  NlpMovieProgressCard: { template: "<div>NLP Card</div>" },
  NlpResultsDrawer: { template: "<div>NLP Drawer</div>" }
};

const moviesGlobalConfig = {
  stubs: {
    ...elementStubs,
    MovieCard: { template: "<div>MovieCardStub</div>" },
    TaskDialog: { template: "<div>TaskDialogStub</div>" },
    ReviewDrawer: { template: "<div>ReviewDrawerStub</div>" }
  }
};

const dashboardGlobalConfig = {
  stubs: {
    ...elementStubs,
    OverviewCards: { template: "<div>电影管理 爬虫队列</div>" },
    TrendPanel: { template: "<div>TrendPanelStub</div>" },
    RecentMovieList: { template: "<div>RecentMovieListStub</div>" }
  }
};

describe("phase views", () => {
  it("renders the login action", () => {
    const wrapper = shallowMount(LoginView, { global: { stubs: elementStubs } });
    expect(wrapper.text()).toContain("立即登录");
  });

  it("renders the dashboard overview cards", () => {
    const wrapper = shallowMount(DashboardView, { global: dashboardGlobalConfig });
    expect(wrapper.text()).toContain("电影管理");
    expect(wrapper.text()).toContain("爬虫队列");
  });

  it("renders the movies page primary actions", () => {
    const wrapper = shallowMount(MoviesView, { global: moviesGlobalConfig });
    expect(wrapper.text()).toContain("新建爬取任务");
    expect(wrapper.text()).toContain("人工扫码验证");
  });

  it("renders the nlp page title", () => {
    const wrapper = shallowMount(NlpView, { global: { stubs: elementStubs } });
    expect(wrapper.text()).toContain("NLP 调度中心");
  });
});
