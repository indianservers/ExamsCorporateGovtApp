import { useState, type ReactNode } from "react";
import { Bell, ChevronDown, LogOut, Menu, ShieldCheck, X } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import type { LucideIcon } from "lucide-react";
import type { Portal } from "@exam/shared-types";
import { useAuth } from "./auth";

export type NavItem = { label: string; to: string; icon: LucideIcon };
export function AppShell({ portal, nav }: { portal: Portal; nav: NavItem[] }) {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const initials = `${user?.first_name?.[0] ?? ""}${user?.last_name?.[0] ?? ""}`;
  return (
    <div className={`app-layout ${portal}-shell`}>
      <aside className={open ? "sidebar open" : "sidebar"}>
        <div className="sidebar-brand">
          <ShieldCheck size={25} />
          <span>
            Exam<span>Sphere</span>
          </span>
          <button
            className="mobile-close"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
          >
            <X />
          </button>
        </div>
        <nav aria-label="Main navigation">
          {nav.map(({ label, to, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setOpen(false)}
            >
              <Icon size={19} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-help">
          <span>Production release</span>
          <strong>ExamSphere operational</strong>
          <p>
            Server scoring, controlled publication and result monitoring are
            operational.
          </p>
        </div>
      </aside>
      {open && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => setOpen(false)}
        />
      )}
      <div className="app-main">
        <header className="topbar">
          <button
            className="menu-button"
            aria-label="Open navigation"
            onClick={() => setOpen(true)}
          >
            <Menu />
          </button>
          <div className="topbar-title">
            <span>
              {portal === "admin" ? "Administration" : "Candidate workspace"}
            </span>
            <strong>Good day, {user?.first_name}</strong>
          </div>
          <div className="topbar-actions">
            <button aria-label="Notifications" className="icon-button">
              <Bell size={20} />
              <i />
            </button>
            <div className="user-chip">
              <span>{initials}</span>
              <div>
                <strong>
                  {user?.first_name} {user?.last_name}
                </strong>
                <small>{user?.roles[0]?.name}</small>
              </div>
              <ChevronDown size={16} />
            </div>
            <button
              className="logout-button"
              onClick={() => void logout()}
              title="Sign out"
            >
              <LogOut size={19} />
            </button>
          </div>
        </header>
        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        {eyebrow && <span>{eyebrow}</span>}
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action}
    </header>
  );
}
