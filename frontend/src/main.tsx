import "./style.css";
import { queryClient } from "./lib/queryClient";
import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Status } from "./Status";
import { SkillsAndAvailabilityPage } from "./features/allocation/SkillsAndAvailabilityPage";
import { AnalyticsAndRisksPage } from "./features/analytics/AnalyticsAndRisksPage";
import { AuthProvider } from "./features/auth/AuthContext";
import { LoginPage, RegisterPage } from "./features/auth/AuthPages";
import { GitHubIntegrationPage } from "./features/github/GitHubIntegrationPage";
import { OrgOnboardingPage } from "./features/orgs/OrgOnboardingPage";
import { TeamPage } from "./features/orgs/TeamPage";
import { ProjectDetailPage } from "./features/projects/ProjectDetailPage";
import { ProjectsPage } from "./features/projects/ProjectsPage";
import { ScheduleTimelinePage } from "./features/scheduling/ScheduleTimelinePage";
import { AppLayout } from "./layouts/AppLayout";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/onboarding" element={<OrgOnboardingPage />} />
            <Route element={<AppLayout />}>
              <Route path="/projects" element={<ProjectsPage />} />
              <Route
                path="/projects/:projectId"
                element={<ProjectDetailPage />}
              />
              <Route
                path="/projects/:projectId/schedule"
                element={<ScheduleTimelinePage />}
              />
              <Route path="/team" element={<TeamPage />} />
              <Route path="/skills" element={<SkillsAndAvailabilityPage />} />
              <Route path="/github" element={<GitHubIntegrationPage />} />
              <Route path="/analytics" element={<AnalyticsAndRisksPage />} />
              <Route path="/status" element={<Status />} />
            </Route>
            <Route path="*" element={<Navigate to="/projects" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
