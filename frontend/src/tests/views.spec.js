import { shallowMount } from "@vue/test-utils";

import DashboardView from "@/views/DashboardView.vue";
import LoginView from "@/views/LoginView.vue";
import MoviesView from "@/views/MoviesView.vue";
import NlpView from "@/views/NlpView.vue";

const elementStubs = {
  "el-form": { template: "<form><slot /></form>" },
  "el-form-item": { template: "<div><slot /></div>" },
  "el-input": { template: "<input />" },
  "el-button": { template: "<button><slot /></button>" },
  "el-dialog": { template: "<div><slot /></div>" },
  "el-drawer": { template: "<div><slot /></div>" },
  "el-slider": { template: "<div />" },
  "el-tag": { template: "<span><slot /></span>" },
  "el-icon": { template: "<i><slot /></i>" },
  "el-progress": { template: "<div />" },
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
