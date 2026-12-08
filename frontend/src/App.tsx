import { Navigate, Route, Routes, useParams } from "react-router-dom";
import { useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LabWorkspacePage } from "./pages/LabWorkspacePage";
import { ReportPage } from "./pages/ReportPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { AdminPage } from "./pages/AdminPage";
import { InstructorPage } from "./pages/InstructorPage";
import { StudentsPage } from "./pages/StudentsPage";
import { VerifyPage } from "./pages/VerifyPage";
import { Spinner, Wordmark } from "./components/ui";
import type { ReactNode } from "react";

const ROLE_RANK = { learner: 0, instructor: 1, admin: 2 } as const;

function RequireRole({ min, children }: { min: "instructor" | "admin"; children: ReactNode }) {
  const { user } = useAuth();
  const rank = user ? ROLE_RANK[user.role] ?? 0 : 0;
  return rank >= ROLE_RANK[min] ? <>{children}</> : <Navigate to="/" replace />;
}

/** Staff-only pages that make no sense for a single local profile (authoring
 * tasks would expose answers; the student roster has no other learners). In solo
 * mode they're hidden from the nav and redirect away if reached by URL. */
function StaffOnly({ children }: { children: ReactNode }) {
  const { soloMode } = useAuth();
  if (soloMode) return <Navigate to="/" replace />;
  return <RequireRole min="instructor">{children}</RequireRole>;
}

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="grid h-full place-items-center px-5">
        <div className="flex flex-col items-center gap-4 animate-rise">
          <Wordmark size="lg" />
          <Spinner label="booting dojo…" />
        </div>
      </div>
    );
  }
  return user ? <>{children}</> : <Navigate to="/login" replace />;
}

/** Remount the lab per task, so moving to the next lab starts from a clean page. */
function KeyedLab() {
  const { taskId = "" } = useParams();
  return <LabWorkspacePage key={taskId} />;
}

function LegacyLabRedirect() {
  const { taskId = "" } = useParams();
  return <Navigate to={`/tasks/${taskId}`} replace />;
}

export default function App() {
  const { soloMode } = useAuth();
  return (
    <Routes>
      {/* Solo mode has no accounts — send auth routes into the curriculum. */}
      <Route path="/login" element={soloMode ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route
        path="/register"
        element={soloMode ? <Navigate to="/" replace /> : <RegisterPage />}
      />
      {/* A shared certificate is public: anyone holding the link can check it. */}
      <Route path="/verify/:certificateId" element={<VerifyPage />} />
      {/* A task IS its lab: a full-screen workspace, outside the page chrome. */}
      <Route path="/tasks/:taskId/lab" element={<LegacyLabRedirect />} />
      <Route
        path="/tasks/:taskId"
        element={
          <Protected>
            <KeyedLab />
          </Protected>
        }
      />
      <Route
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route path="/" element={<DashboardPage />} />
        <Route path="/report" element={<ReportPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route
          path="/instructor"
          element={
            <StaffOnly>
              <InstructorPage />
            </StaffOnly>
          }
        />
        <Route
          path="/students"
          element={
            <StaffOnly>
              <StudentsPage />
            </StaffOnly>
          }
        />
        <Route
          path="/admin"
          element={
            <RequireRole min="admin">
              <AdminPage />
            </RequireRole>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
