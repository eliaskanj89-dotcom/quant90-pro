import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useEffect } from "react";
import { AdminLayout, SiteLayout } from "./layouts/Layouts";
import * as Admin from "./pages/admin";
import * as Site from "./pages/site";
import * as Pub from "./pages/public";
import { PickPage } from "./pages/views";
import { EventCenter, EventPage, ForecastArchivePage, ModelRecordPage, TeamPage } from "./pages/centre";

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
        <Route element={<SiteLayout />}>
          <Route index element={<Site.HomePage />} />
          <Route path="plays" element={<Site.PlaysPage />} />
          <Route path="about" element={<Site.AboutPage />} />
          <Route path="methodology" element={<Site.MethodologyPage />} />
          <Route path="contact" element={<Site.ContactPage />} />
          <Route path="parlays" element={<Site.ParlaysPage />} />
          <Route path="results" element={<Site.ResultsPage />} />
          <Route path="membership" element={<Site.MembershipPage />} />
          <Route path="account" element={<Site.AccountRoute />} />
          <Route path="login" element={<Site.AccountRoute mode="login" />} />
          <Route path="register" element={<Site.AccountRoute mode="register" />} />
          <Route path="plays/:id" element={<PickPage />} />
          <Route path="how-we-count" element={<Site.HowWeCount />} />
          <Route path="faq" element={<Site.FaqPage />} />
          <Route path="terms" element={<Pub.Terms />} />
          <Route path="privacy" element={<Pub.Privacy />} />
          <Route path="responsible-gambling" element={<Pub.ResponsibleGambling />} />
        </Route>
        <Route element={<AdminLayout />}>
          <Route path="events" element={<EventCenter base="" />} />
          <Route path="events/:id" element={<EventPage />} />
          <Route path="teams/:sport/:name" element={<TeamPage />} />
          <Route path="model-record" element={<ModelRecordPage />} />
          <Route path="forecast-archive" element={<ForecastArchivePage />} />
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
        <Route path="app/*" element={<Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}
