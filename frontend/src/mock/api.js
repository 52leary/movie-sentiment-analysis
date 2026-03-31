export const dashboardCards = [
  { label: "电影管理", value: "128 部", color: "#4480F7", icon: "Film" },
  { label: "爬虫队列", value: "03 个", color: "#F5A623", icon: "Connection" },
  { label: "NLP分析任务", value: "38000 条", color: "#20C997", icon: "DataAnalysis" },
  { label: "系统看板", value: "99.9%", color: "#8B5CF6", icon: "PieChart" }
];

export const dashboardTrend = {
  dates: ["03-25", "03-26", "03-27", "03-28", "03-29", "03-30", "03-31"],
  reviewSeries: [120, 350, 890, 630, 720, 810, 920],
  nlpSeries: [100, 300, 800, 580, 690, 760, 880]
};

export const recentMovies = [
  { id: 1, title: "肖申克的救赎", subtitle: "剧情 | 2026-03-31", reviews: 8500, accent: "#4480F7" },
  { id: 2, title: "霸王别姬", subtitle: "剧情 | 2026-03-30", reviews: 7210, accent: "#F5A623" },
  { id: 3, title: "让子弹飞", subtitle: "喜剧 | 2026-03-29", reviews: 6050, accent: "#20C997" }
];

export const movies = [
  {
    id: 1001,
    title: "肖申克的救赎",
    doubanId: "1292052",
    reviewCount: 8500,
    spiderStatus: "idle",
    posterUrl: "https://img3.doubanio.com/view/photo/s_ratio_poster/public/p480747492.jpg"
  }
];

export const reviews = [
  { id: 1, author: "用户A", content: "自由的具象化，伟大的电影！", ratingStars: 5, publishTime: "2008-01-01" },
  { id: 2, author: "用户B", content: "每次重看都能找到新的力量。", ratingStars: 5, publishTime: "2012-02-13" }
];

export const reportWordcloud = [
  { name: "震撼", value: 2500 },
  { name: "自由", value: 1800 },
  { name: "希望", value: 1500 },
  { name: "救赎", value: 1200 },
  { name: "经典", value: 1000 }
];
