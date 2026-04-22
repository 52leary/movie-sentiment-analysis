const AUTH_STORAGE_KEY = "movie-pulse.auth";

const ROLE_HOME = {
  admin: "/dashboard",
  user: "/user"
};

function hasWindow() {
  return typeof window !== "undefined";
}

export function readAuthSession() {
  if (!hasWindow()) {
    return null;
  }
  const raw = window.localStorage.getItem(AUTH_STORAGE_KEY);
  if (!raw) {
    return null;
  }
  try {
    return JSON.parse(raw);
  } catch {
    window.localStorage.removeItem(AUTH_STORAGE_KEY);
    return null;
  }
}

export function saveAuthSession(session) {
  if (!hasWindow()) {
    return;
  }
  window.localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session));
}

export function clearAuthSession() {
  if (!hasWindow()) {
    return;
  }
  window.localStorage.removeItem(AUTH_STORAGE_KEY);
}

export function isAuthenticated() {
  const session = readAuthSession();
  return Boolean(session?.token && session?.user?.role);
}

export function resolveHomePath(role = "admin") {
  return ROLE_HOME[role] || ROLE_HOME.admin;
}

export function getAvatarText(user) {
  const username = String(user?.display_name || user?.username || "").trim();
  return username ? username.slice(0, 1).toUpperCase() : "A";
}

export function getGreeting(user) {
  const role = String(user?.role || "admin");
  const username = String(user?.display_name || user?.username || role).trim();
  return {
    title: `Hello ${username}, welcome back!`,
    accent: role === "user" ? "user" : "admin"
  };
}
