import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import "./index.css";
import Layout from "./components/Layout";
import { ToastProvider } from "./components/ui";
import { AuthProvider, useAuth } from "./lib/auth";
import History from "./pages/History";
import Metrics from "./pages/Metrics";
import NewMeeting from "./pages/NewMeeting";
import Review from "./pages/Review";
import Run from "./pages/Run";
import Send from "./pages/Send";
import Settings from "./pages/Settings";
import SignIn from "./pages/SignIn";

function Protected({ children }) {
  const { user, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return null;
  return user ? children : <Navigate to="/signin" state={{ from: loc.pathname }} replace />;
}

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <ToastProvider>
          <Routes>
            <Route path="/signin" element={<SignIn />} />
            <Route element={<Protected><Layout /></Protected>}>
              <Route path="/" element={<Navigate to="/new" replace />} />
              <Route path="/new" element={<NewMeeting />} />
              <Route path="/runs/:id" element={<Run />} />
              <Route path="/runs/:id/review" element={<Review />} />
              <Route path="/runs/:id/send" element={<Send />} />
              <Route path="/history" element={<History />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="/metrics" element={<Metrics />} />
            </Route>
            <Route path="*" element={<Navigate to="/new" replace />} />
          </Routes>
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);
