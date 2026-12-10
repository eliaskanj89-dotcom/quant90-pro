import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useEffect } from "react";
import { AdminLayout, MemberLayout, PublicLayout } from "./layouts/Layouts";
import * as Admin from "./pages/admin";
import * as Member from "./pages/member";
import * as Pub from "./pages/public";
import { PickPage } from "./pages/views";
import { EventPage, ForecastArchivePage, ModelRecordPage, TeamPage } from "./pages/centre";

function ScrollTop() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}

export function App() {
  return (
    <>
      <ScrollTop />
      <Routes>
        <Route element={<PublicLayout />}>
          <Route index element={<Pub.Home />} />
          <Route path="events" element={<Pub.EventsPage />} />
          <Route path="events/:id" element={<EventPage />} />
          <Route path="research" element={<Pub.ResearchPage />} />
          <Route path="parlays" element={<Pub.ParlaysPage />} />
          <Route path="picks/:id" element={<PickPage />} />
          <Route path="track-record" element={<Pub.TrackPage />} />
          <Route path="model-record" element={<ModelRecordPage />} />
          <Route path="forecast-archive" element={<ForecastArchivePage />} />
          <Route path="teams/:sport/:name" element={<TeamPage />} />
          <Route path="membership" element={<Pub.Pricing />} />
          <Route path="about" element={<Pub.About />} />
          <Route path="methodology" element={<Pub.Methodology />} />
          <Route path="login" element={<Pub.AuthPage mode="login" />} />
          <Route path="register" element={<Pub.AuthPage mode="register" />} />
          <Route path="faq" element={<Pub.Faq />} />
          <Route path="terms" element={<Pub.Terms />} />
          <Route path="privacy" element={<Pub.Privacy />} />
          <Route path="responsible-gambling" element={<Pub.ResponsibleGambling />} />
        </Route>
        <Route path="app" element={<MemberLayout />}>
          <Route index element={<Navigate to="today" replace />} />
          <Route path="today" element={<Member.Today />} />
          <Route path="picks" element={<Member.Picks />} />
          <Route path="parlays" element={<Member.Parlays />} />
          <Route path="results" element={<Member.Results />} />
          <Route path="account" element={<Member.Account />} />
          <Route path="picks/:id" element={<PickPage />} />
          <Route path="events/:id" element={<EventPage />} />
          <Route path="teams/:sport/:name" element={<TeamPage />} />
        </Route>
        <Route path="admin" element={<AdminLayout />}>
          <Route index element={<Admin.Overview />} />
          <Route path="events" element={<Admin.Events />} />
          <Route path="data" element={<Admin.Data />} />
          <Route path="research" element={<Admin.Research />} />
          <Route path="entries" element={<Admin.Entries />} />
          <Route path="record" element={<Admin.Record />} />
          <Route path="customers" element={<Admin.Customers />} />
          <Route path="pricing" element={<Admin.Pricing />} />
          <Route path="automation" element={<Admin.Automation />} />
          <Route path="audit" element={<Admin.Audit />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}
