import { createRouter, createWebHistory } from "vue-router";

const LoginView = () => import("@/views/LoginView.vue");
const DashboardView = () => import("@/views/DashboardView.vue");
const MoviesView = () => import("@/views/MoviesView.vue");
const NlpView = () => import("@/views/NlpView.vue");
const ReportsView = () => import("@/views/ReportsView.vue");
const AppLayout = () => import("@/layouts/AppLayout.vue");

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: LoginView
    },
    {
      path: "/",
      component: AppLayout,
      redirect: "/dashboard",
      children: [
        {
          path: "dashboard",
          name: "dashboard",
          component: DashboardView
        },
        {
          path: "movies",
          name: "movies",
          component: MoviesView
        },
        {
          path: "nlp",
          name: "nlp",
          component: NlpView
        },
        {
          path: "reports",
          name: "reports",
          component: ReportsView
        }
      ]
    }
  ]
});

export default router;
