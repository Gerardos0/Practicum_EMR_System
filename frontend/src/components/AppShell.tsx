import { Suspense, useEffect, useState } from "react";
import { Box } from "@mui/material";
import { Outlet, useLocation } from "react-router-dom";
import { utep } from "../theme/tokens";
import AppHeader from "./AppHeader";
import SideNav from "./SideNav";
import { PageHeadingProvider } from "./PageHeading";
import RouteFallback from "./RouteFallback";
import { preloadRoutes } from "./preloadRoutes";
import { prefetch } from "../api/client";
import { useAuth } from "../features/auth/useSession";

export default function AppShell() {
  const [navOpen, setNavOpen] = useState(false);
  const location = useLocation();
  const visitMode = location.pathname.startsWith("/simulations");
  const { session } = useAuth();
  const role = session?.activeRole;
  const courseId = session?.courseId;

  useEffect(() => {
    if (role) preloadRoutes(role);
  }, [role]);

  // Warm the lists the sidebar pages open with, so the first click shows data at once.
  useEffect(() => {
    if (!courseId || !role) return;
    if (role === "student" || role === "instructor" || role === "course_coordinator") {
      prefetch("/patients", { course_id: courseId, role });
    }
    if (role === "student") prefetch("/my-grades", { role, course_id: courseId });
  }, [role, courseId]);

  return (
    <PageHeadingProvider>
      <Box sx={{ display: "flex", height: "100%", overflow: "hidden", bgcolor: "background.default" }}>
        <Box
          component="a" href="#main"
          sx={{
            position: "absolute", left: 8, top: -48, zIndex: 2000, px: 2, py: 1, borderRadius: 1,
            bgcolor: utep.navy, color: "#fff", fontWeight: 700, "&:focus": { top: 8 },
          }}
        >
          Skip to content
        </Box>

        {!visitMode && <SideNav mobileOpen={navOpen} onClose={() => setNavOpen(false)} />}

        <Box sx={{ flex: 1, minWidth: 0, minHeight: 0, display: "flex", flexDirection: "column" }}>
          {!visitMode && <AppHeader onOpenNav={() => setNavOpen(true)} />}
          <Box
            component="main"
            id="main"
            tabIndex={-1}
            sx={{
              flex: 1, minHeight: 0, overflow: "auto", display: "flex", flexDirection: "column",
              p: visitMode ? 0 : { xs: 1.5, md: 2 },
              outline: "none",
            }}
          >
            <Suspense fallback={<RouteFallback />}>
              <Outlet />
            </Suspense>
          </Box>
        </Box>
      </Box>
    </PageHeadingProvider>
  );
}
