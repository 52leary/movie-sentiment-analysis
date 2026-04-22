import { createRouter, createWebHistory } from "vue-router";

import { readAuthSession, resolveHomePath } from "@/utils/auth";

const LoginView = () => import("@/views/LoginView.vue");
const DashboardView = () => import("@/views/DashboardView.vue");
const MoviesView = () => import("@/views/MoviesView.vue");
const NlpView = () => import("@/views/NlpView.vue");
const ReportsView = () => import("@/views/ReportsView.vue");
const UserHomeView = () => import("@/views/UserHomeView.vue");
const AppLayout = () => import("@/layouts/AppLayout.vue");
const UserLayout = () => import("@/layouts/UserLayout.vue");

function getAllowedRoles(to) {
  return to.matched.flatMap((record) => record.meta?.roles || []);
}

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: LoginView
    },
    {
      path: "/user",
      component: UserLayout,
      meta: {
        requiresAuth: true,
        roles: ["user"]
      },
      children: [
        {
          path: "",
          name: "user-home",
          component: UserHomeView
        }
      ]
    },
    {
      path: "/",
      component: AppLayout,
      meta: {
        requiresAuth: true,
        roles: ["admin"]
      },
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

router.beforeEach((to) => {
  const session = readAuthSession();
  const requiresAuth = to.matched.some((record) => record.meta?.requiresAuth);

  if (to.name === "login") {
    if (!session?.token || !session?.user?.role) {
      return true;
    }
    return to.query.redirect && typeof to.query.redirect === "string"
      ? to.query.redirect
      : resolveHomePath(session.user.role);
  }

  if (!requiresAuth) {
    return true;
  }

  if (!session?.token || !session?.user?.role) {
    return {
      name: "login",
      query: { redirect: to.fullPath }
    };
  }

  const allowedRoles = getAllowedRoles(to);
  if (allowedRoles.length && !allowedRoles.includes(session.user.role)) {
    return resolveHomePath(session.user.role);
  }

  return true;
});

export default router;
