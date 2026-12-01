import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Wordmark } from "./ui";
import { Backdrop } from "./Backdrop";

const BASE_NAV = [
  { to: "/", label: "Skill map", end: true },
  { to: "/report", label: "Report" },
  { to: "/profile", label: "Profile" },
  { to: "/settings", label: "Settings" },
];

const RANK = { learner: 0, instructor: 1, admin: 2 } as const;

export function Layout() {
  const { user, logout, soloMode } = useAuth();
  const navigate = useNavigate();

  // Role-gated nav. The solo profile is auto-admin, but solo is a single learner
  // working through the curriculum — so the staff tools that would undermine that
  // are hidden: "Tasks" (authoring, which exposes answers/flags/solutions) and
  // "Students" (a roster of other learners). Only "Admin" stays, so the operator
  // can still reach Instance settings (e.g. to switch to hosted mode).
  const rank = user ? RANK[user.role] ?? 0 : 0;
  const staff = !soloMode && rank >= RANK.instructor;
  const navItems = [
    ...BASE_NAV,
    ...(staff ? [{ to: "/instructor", label: "Tasks" }] : []),
    ...(staff ? [{ to: "/students", label: "Students" }] : []),
    ...(rank >= RANK.admin ? [{ to: "/admin", label: "Admin" }] : []),
  ];

  return (
    <div className="relative isolate flex min-h-full flex-col">
      <Backdrop />
      <header className="sticky top-0 z-20 border-b print:hidden border-white/[0.06] bg-ink-950/95">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-2.5 sm:gap-4 sm:px-5">
          <Link to="/" className="shrink-0 rounded-md" aria-label="MASDojo home">
            <Wordmark size="sm" />
          </Link>

          <nav className="-mr-2 flex min-w-0 items-center gap-0.5 overflow-x-auto sm:mr-0 sm:gap-1" aria-label="primary">
            {navItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `shrink-0 whitespace-nowrap rounded-md px-2.5 py-1 text-sm transition-colors sm:px-3 ${
                    isActive ? "bg-ink-700 text-zinc-50" : "text-zinc-500 hover:text-zinc-200"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
            {!soloMode && (
              <button
                className="ml-2 rounded-md px-3 py-1 text-sm text-zinc-500 transition-colors hover:text-signal-red"
                onClick={() => {
                  logout();
                  navigate("/login");
                }}
                title={user?.display_name ? `Signed in as ${user.display_name}` : "Sign out"}
              >
                Sign out
              </button>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-5 pb-16 pt-10 print:p-0">
        <Outlet />
      </main>
    </div>
  );
}
