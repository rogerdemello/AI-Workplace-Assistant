import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useEffect } from "react";
import { toast } from "sonner";
import { MARK_API_ERROR_EVENT, type ApiErrorDetail } from "@/lib/api/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ChatProvider } from "@/contexts/ChatContext";
import { AuthProvider } from "@/contexts/AuthContext";
import { ChatWidget } from "@/components/chat/ChatWidget";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";

import Landing from "./pages/Landing";
import Login from "./pages/Login";
const Employee = lazy(() => import("./pages/Employee"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const ChatPage = lazy(() => import("./pages/ChatPage"));
const Tickets = lazy(() => import("./pages/Tickets"));
const Requests = lazy(() => import("./pages/Requests"));
const Employees = lazy(() => import("./pages/Employees"));
const EmployeeProfile = lazy(() => import("./pages/EmployeeProfile"));
const Manager = lazy(() => import("./pages/Manager"));
const Surveys = lazy(() => import("./pages/Surveys"));
const EmailAssistant = lazy(() => import("./pages/EmailAssistant"));
const Admin = lazy(() => import("./pages/Admin"));
const Billing = lazy(() => import("./pages/Billing"));
const KnowledgeBase = lazy(() => import("./pages/KnowledgeBase"));
const OAuthCallback = lazy(() => import("./pages/OAuthCallback"));
const Rooms = lazy(() => import("./pages/Rooms"));
import NotFound from "./pages/NotFound.tsx";

const queryClient = new QueryClient();

/** One deduplicated toast when the API starts failing, instead of screens silently showing empty data. */
function ApiErrorNotifier() {
  useEffect(() => {
    let last = 0;
    const onError = (event: Event) => {
      const { status, path } = (event as CustomEvent<ApiErrorDetail>).detail;
      if (status === 401) return; // handled by the auth-invalid flow
      const now = Date.now();
      if (now - last < 10000) return;
      last = now;
      if (status === 403) toast.error("You don't have access to some of this data.");
      else if (status === 0) toast.error("Can't reach the MARK server. Check your connection and try again.");
      else if (status === 429) toast.error("Too many requests — please slow down for a moment.");
      else toast.error(`Something went wrong loading data (${status}).`, { description: path.split("?")[0] });
    };
    window.addEventListener(MARK_API_ERROR_EVENT, onError);
    return () => window.removeEventListener(MARK_API_ERROR_EVENT, onError);
  }, []);
  return null;
}

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <AuthProvider>
        <ChatProvider>
          <Toaster />
          <Sonner />
          <ApiErrorNotifier />
          <BrowserRouter>
            <Suspense fallback={<div className="min-h-screen grid place-items-center text-sm text-muted-foreground" role="status">Loading…</div>}>
            <Routes>
              <Route path="/" element={<Landing />} />
              <Route path="/login" element={<Login />} />
              <Route
                path="/employee"
                element={
                  <ProtectedRoute roles={["employee"]}>
                    <Employee />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/dashboard"
                element={
                  <ProtectedRoute roles={["hr"]}>
                    <Dashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/chat"
                element={
                  <ProtectedRoute>
                    <ChatPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/tickets"
                element={
                  <ProtectedRoute roles={["hr", "manager"]}>
                    <Tickets />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/requests"
                element={
                  <ProtectedRoute>
                    <Requests />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/employees"
                element={
                  <ProtectedRoute roles={["hr"]}>
                    <Employees />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/employees/:id"
                element={
                  <ProtectedRoute>
                    <EmployeeProfile />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/manager"
                element={
                  <ProtectedRoute roles={["manager"]}>
                    <Manager />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/surveys"
                element={
                  <ProtectedRoute>
                    <Surveys />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/email-assistant"
                element={
                  <ProtectedRoute roles={["hr"]}>
                    <EmailAssistant />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/knowledge-base"
                element={
                  <ProtectedRoute roles={["hr"]}>
                    <KnowledgeBase />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin"
                element={
                  <ProtectedRoute roles={["hr"]}>
                    <Admin />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/billing"
                element={
                  <ProtectedRoute roles={["hr"]}>
                    <Billing />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/rooms"
                element={
                  <ProtectedRoute>
                    <Rooms />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/oauth/callback/:provider"
                element={
                  <ProtectedRoute>
                    <OAuthCallback />
                  </ProtectedRoute>
                }
              />
              <Route path="*" element={<NotFound />} />
            </Routes>
            </Suspense>
            <ChatWidget />
          </BrowserRouter>
        </ChatProvider>
      </AuthProvider>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
