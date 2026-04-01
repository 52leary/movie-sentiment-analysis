import { mount } from "@vue/test-utils";

import MovieCard from "@/components/movies/MovieCard.vue";

const stubs = {
  "el-button": {
    template: "<button><slot /></button>"
  },
  "el-tag": {
    template: "<span><slot /></span>"
  }
};

describe("movie card fallback display", () => {
  it("renders fallback title when title is empty", () => {
    const wrapper = mount(MovieCard, {
      props: {
        movie: {
          id: 1,
          title: "",
          doubanId: "1292052",
          reviewCount: 0,
          spiderStatus: "idle",
          posterUrl: ""
        }
      },
      global: { stubs }
    });

    expect(wrapper.text()).toContain("豆瓣电影 1292052");
  });

  it("uses local placeholder poster when poster url is missing", () => {
    const wrapper = mount(MovieCard, {
      props: {
        movie: {
          id: 2,
          title: "测试电影",
          doubanId: "1111111",
          reviewCount: 0,
          spiderStatus: "idle",
          posterUrl: ""
        }
      },
      global: { stubs }
    });

    const src = wrapper.get("img").attributes("src");
    expect(src).toMatch(/^data:image\/svg\+xml/);
  });
});
