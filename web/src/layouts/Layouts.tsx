import { CalendarDays, CircleUser, LayoutDashboard, ListChecks, Layers, Moon, Sun, Trophy, Users, Settings2, Activity, ScrollText, Database, FlaskConical, BadgeDollarSign, FileCheck2, Menu, X } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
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

export function PublicLayout() {
  const { me, config } = useSession();
  const [open, setOpen] = useState(false);
  const nav = [["/events", "Events"], ["/research", "Research"], ["/parlays", "Parlays"], ["/track-record", "Track record"], ["/membership", "Membership"], ["/methodology", "Methodology"]];
  return (
    <div className="flex min-h-dvh flex-col">
      <DemoBanner />
      <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur-sm">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-4">
          <Logo />
          <nav className="hidden items-center gap-1 lg:flex" aria-label="Main">{nav.map(([to, t]) => <NavLink key={to} to={to} className={link}>{t}</NavLink>)}</nav>
          <div className="ml-auto flex items-center gap-2">
            <ThemeToggle />
            {me ? <LinkButton to={me.role === "admin" ? "/admin" : "/app/today"} variant="primary">Open dashboard</LinkButton>
              : <><LinkButton to="/login" variant="ghost" className="hidden sm:inline-flex">Log in</LinkButton><LinkButton to="/register" variant="primary">Join free</LinkButton></>}
            <button className="grid h-9 w-9 place-items-center rounded-md text-muted hover:bg-raised lg:hidden" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}</button>
          </div>
        </div>
        {open && <nav className="border-t border-line px-4 py-2 lg:hidden" aria-label="Mobile">{nav.map(([to, t]) => <NavLink key={to} to={to} onClick={() => setOpen(false)} className={({ isActive }) => cx("block rounded-md px-2 py-2.5 text-sm", isActive ? "bg-raised font-medium" : "text-muted")}>{t}</NavLink>)}
          {!me && <NavLink to="/login" onClick={() => setOpen(false)} className="block rounded-md px-2 py-2.5 text-sm text-muted">Log in</NavLink>}</nav>}
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8"><Outlet /></main>
      <footer className="border-t border-line bg-surface">
        <div className="mx-auto grid max-w-6xl gap-6 px-4 py-8 text-sm md:grid-cols-4">
          <div className="md:col-span-2"><Logo /><p className="mt-2 max-w-md text-muted">Data over instinct. Sports statistics and research with a permanent public record. QUANT90 is for adults only and does not accept wagers or handle betting funds.</p>
            <p className="mt-3 max-w-md text-xs text-muted">{config?.helpline}</p></div>
          <div className="space-y-1.5"><p className="font-medium">Product</p>{[["/events", "Events"], ["/research", "Research and picks"], ["/track-record", "Track record"], ["/forecast-archive", "Forecast archive"], ["/membership", "Membership"], ["/faq", "FAQ"]].map(([to, t]) => <Link key={to} className="block text-muted hover:text-ink" to={to}>{t}</Link>)}</div>
          <div className="space-y-1.5"><p className="font-medium">Company</p>{[["/about", "About"], ["/methodology", "Methodology"], ["/terms", "Terms"], ["/privacy", "Privacy"], ["/responsible-gambling", "Responsible gambling"]].map(([to, t]) => <Link key={to} className="block text-muted hover:text-ink" to={to}>{t}</Link>)}</div>
        </div>
        <p className="border-t border-line px-4 py-3 text-center text-xs text-muted">18+ only. Research is information, not advice, and results are never guaranteed. Past performance does not predict future results.</p>
      </footer>
    </div>
  );
}

const memberNav = [["/app/today", "Today", CalendarDays], ["/app/picks", "Picks", ListChecks], ["/app/parlays", "Parlays", Layers], ["/app/results", "Results", Trophy], ["/app/account", "Account", CircleUser]] as const;

export function MemberLayout() {
  const { me, loading } = useSession();
  const loc = useLocation();
  if (loading) return null;
  if (!me) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  return (
    <div className="flex min-h-dvh flex-col pb-16 md:pb-0">
      <DemoBanner />
      <header className="sticky top-0 z-30 border-b border-line bg-surface">
        <div className="mx-auto flex h-14 max-w-5xl items-center gap-6 px-4">
          <Logo />
          <nav className="hidden items-center gap-1 md:flex" aria-label="Dashboard">{memberNav.map(([to, t]) => <NavLink key={to} to={to} className={link}>{t}</NavLink>)}</nav>
          <div className="ml-auto flex items-center gap-2"><Badge tone={me.vip_access ? "accent" : "neutral"}>{me.vip_access ? "VIP" : "Free"}</Badge><ThemeToggle /></div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6"><Outlet /></main>
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-line bg-surface md:hidden" aria-label="Dashboard">
        {memberNav.map(([to, t, Icon]) => (
          <NavLink key={to} to={to} className={({ isActive }) => cx("flex h-14 flex-col items-center justify-center gap-0.5 text-[11px]", isActive ? "text-accent" : "text-muted")}><Icon className="h-5 w-5" aria-hidden />{t}</NavLink>
        ))}
      </nav>
    </div>
  );
}

const adminNav = [["/admin", "Overview", LayoutDashboard, true], ["/admin/events", "Events", CalendarDays], ["/admin/data", "Data and providers", Database], ["/admin/research", "Statistical research", FlaskConical], ["/admin/entries", "Research entries", FileCheck2], ["/admin/record", "Published record", Trophy], ["/admin/customers", "Customers", Users], ["/admin/pricing", "Pricing and settings", BadgeDollarSign], ["/admin/automation", "Automation logs", Activity], ["/admin/audit", "Audit log", ScrollText]] as const;

export function AdminLayout() {
  const { me, loading, logout } = useSession();
  const [open, setOpen] = useState(false);
  if (loading) return null;
  if (!me) return <Navigate to="/login" replace />;
  if (me.role !== "admin") return <Navigate to="/app/today" replace />;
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
