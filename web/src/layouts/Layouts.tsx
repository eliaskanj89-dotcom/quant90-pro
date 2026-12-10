import { CalendarDays, CircleUser, LayoutDashboard, Layers, Moon, Sun, Trophy, Users, Settings2, Activity, ScrollText, Database, FlaskConical, BadgeDollarSign, FileCheck2, Menu } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Navigate, Outlet } from "react-router-dom";
import { Badge, Button, LinkButton, cx } from "../ui";
import { useSession, useTheme } from "../lib/session";

export const Logo = () => (
  <Link to="/" className="flex items-center gap-2 font-semibold tracking-tight" aria-label="QUANT90 home">
    <span className="grid h-6 w-6 place-items-center rounded-sm bg-ink text-[13px] font-bold text-bg">Q</span><span>QUANT90</span>
  </Link>
);

export function ThemeToggle() {
  const { dark, toggle } = useTheme();
  return <button onClick={toggle} aria-label={dark ? "Switch to light mode" : "Switch to dark mode"} className="grid h-9 w-9 place-items-center rounded-md text-muted hover:bg-raised hover:text-ink">{dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}</button>;
}

const link = ({ isActive }: { isActive: boolean }) => cx("rounded-md px-2.5 py-1.5 text-sm", isActive ? "bg-raised font-medium text-ink" : "text-muted hover:text-ink");

function DemoBanner() {
  const { config } = useSession();
  if (!config?.demo_mode) return null;
  return <div className="border-b border-warn/50 bg-warn/10 px-4 py-1.5 text-center text-xs font-medium text-warn">DEMO DATA: members, selections and results shown here are illustrative, not real selections and not a track record.</div>;
}

const siteNav: readonly (readonly [string, string, typeof CalendarDays, boolean?])[] = [["/plays", "Today's plays", CalendarDays], ["/parlays", "Parlays", Layers], ["/results", "Results", Trophy], ["/membership", "Membership", BadgeDollarSign], ["/account", "Account", CircleUser]];

export function SiteLayout() {
  const { me, config } = useSession();
  return (
    <div className="flex min-h-dvh flex-col pb-16 md:pb-0">
      <DemoBanner />
      <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur-sm">
        <div className="mx-auto flex h-14 max-w-5xl items-center gap-8 px-4">
          <Logo />
          <nav className="hidden items-center gap-1 md:flex" aria-label="Main">{siteNav.map(([to, t, , end]) => <NavLink key={to} to={to} end={!!end} className={link}>{t}</NavLink>)}</nav>
          <div className="ml-auto flex items-center gap-2">
            {me?.vip_access && <Badge tone="accent">VIP</Badge>}
            {me?.role === "admin" && <LinkButton to="/admin" variant="ghost">Admin</LinkButton>}
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 md:py-8"><Outlet /></main>
      <footer className="border-t border-line bg-surface px-4 py-6 text-xs text-muted">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-2">
          <p>18+ only. Information, not advice. Results are hypothetical and never guaranteed. We do not take bets.</p>
          <nav className="flex flex-wrap gap-x-4 gap-y-1" aria-label="Legal">{[["/about", "About"], ["/methodology", "Methodology"], ["/how-we-count", "How we count"], ["/faq", "FAQ"], ["/contact", "Contact"], ["/terms", "Terms"], ["/privacy", "Privacy"], ["/responsible-gambling", "Responsible gambling"]].map(([to, t]) => <Link key={to} className="hover:text-ink" to={to}>{t}</Link>)}</nav>
        </div>
        {config?.helpline && <p className="mx-auto mt-2 max-w-5xl">{config.helpline}</p>}
      </footer>
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-line bg-surface md:hidden" aria-label="Main">
        {siteNav.map(([to, t, Icon, end]) => (
          <NavLink key={to} to={to} end={!!end} className={({ isActive }) => cx("flex h-14 flex-col items-center justify-center gap-0.5 text-[11px]", isActive ? "font-medium text-accent" : "text-muted")}><Icon className="h-5 w-5" aria-hidden />{t.replace("Today's plays", "Today")}</NavLink>
        ))}
      </nav>
    </div>
  );
}

const adminNav = [["/admin", "Overview", LayoutDashboard, true], ["/events", "Event centre", CalendarDays], ["/model-record", "Model record", FlaskConical], ["/forecast-archive", "Forecast archive", FileCheck2], ["/admin/events", "Stored events", CalendarDays], ["/admin/data", "Data and providers", Database], ["/admin/research", "Statistical research", FlaskConical], ["/admin/entries", "Research entries", FileCheck2], ["/admin/record", "Published record", Trophy], ["/admin/customers", "Customers", Users], ["/admin/pricing", "Pricing and settings", BadgeDollarSign], ["/admin/automation", "Automation logs", Activity], ["/admin/audit", "Audit log", ScrollText]] as const;

export function AdminLayout() {
  const { me, loading, logout } = useSession();
  const [open, setOpen] = useState(false);
  if (loading) return null;
  if (!me) return <Navigate to="/login" replace />;
  if (me.role !== "admin") return <Navigate to="/" replace />;
  const side = (
    <nav className="space-y-0.5" aria-label="Admin">
      {adminNav.map(([to, t, Icon, end]) => <NavLink key={to} to={to} end={!!end} onClick={() => setOpen(false)} className={({ isActive }) => cx("flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm", isActive ? "bg-raised font-medium" : "text-muted hover:text-ink")}><Icon className="h-4 w-4" aria-hidden />{t}</NavLink>)}
    </nav>
  );
  return (
    <div className="min-h-dvh md:grid md:grid-cols-[232px_1fr]">
      <aside className="hidden border-r border-line bg-surface p-3 md:block"><div className="mb-4 flex items-center justify-between px-1"><Logo /><Badge tone="warn">Admin</Badge></div>{side}
        <div className="mt-6 border-t border-line pt-3 text-xs text-muted"><p className="truncate px-2.5">{me.email}</p><Button variant="ghost" className="mt-1 w-full justify-start" onClick={() => logout()}>Log out</Button></div></aside>
      <div className="min-w-0">
        <header className="flex h-14 items-center gap-3 border-b border-line bg-surface px-4 md:hidden"><button aria-label="Menu" onClick={() => setOpen(!open)}><Menu className="h-5 w-5" /></button><Logo /><Badge tone="warn">Admin</Badge><span className="ml-auto"><ThemeToggle /></span></header>
        {open && <div className="border-b border-line bg-surface p-3 md:hidden">{side}</div>}
        <div className="hidden h-14 items-center justify-end gap-2 border-b border-line bg-surface px-4 md:flex"><Settings2 className="h-4 w-4 text-muted" /><span className="text-xs text-muted">Admin workspace</span><ThemeToggle /></div>
        <main className="p-4 md:p-6"><Outlet /></main>
      </div>
    </div>
  );
}
