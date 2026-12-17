import React from 'react';
import { Link, NavLink, useNavigate, useParams } from 'react-router-dom';
import { BrandLogo } from './BrandLogo';
import { useAuth } from '../context/AuthContext';
import {
  LayoutDashboard,
  PlusCircle,
  UploadCloud,
  ScanFace,
  Users,
  LogOut,
  ArrowLeft,
} from 'lucide-react';

export function AdminLayout({ title, subtitle, tripTitle, actions, children }) {
  const { user, logout } = useAuth();
  const { tripId } = useParams();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/admin/login');
  };

  const navLinkClass = ({ isActive }) =>
    `flex shrink-0 items-center gap-2 rounded-xl px-3.5 py-2 text-xs sm:text-sm font-medium whitespace-nowrap transition-colors ${
      isActive
        ? 'bg-accent-soft text-accent-dark'
        : 'text-ink-muted hover:bg-zinc-100 hover:text-ink'
    }`;

  return (
    <div className="min-h-screen bg-canvas">
      <header className="sticky top-0 z-30 border-b border-zinc-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <BrandLogo to="/admin" />
            <span className="hidden rounded-full border border-zinc-200 bg-canvas px-2.5 py-0.5 text-xs font-medium text-ink-muted sm:inline-block">
              Photographer Console
            </span>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <span className="hidden max-w-[180px] truncate text-xs text-ink-subtle md:inline">
              {user?.email}
            </span>
            <button onClick={handleLogout} className="btn-ghost !px-2.5 !py-1.5 text-xs">
              <LogOut className="h-4 w-4" />
              <span className="hidden xs:inline sm:inline">Sign out</span>
            </button>
          </div>
        </div>

        {/* Mobile / Tablet Compact Nav Bar */}
        <div className="border-t border-zinc-100 bg-white px-4 py-2 lg:hidden">
          <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
            <NavLink to="/admin" end className={navLinkClass}>
              <LayoutDashboard className="h-4 w-4" />
              All Trips
            </NavLink>
            <NavLink to="/admin/trips/new" className={navLinkClass}>
              <PlusCircle className="h-4 w-4" />
              New Trip
            </NavLink>
            {tripId && (
              <>
                <span className="mx-1 h-4 w-px shrink-0 bg-zinc-200" />
                <NavLink to={`/admin/trips/${tripId}/upload`} className={navLinkClass}>
                  <UploadCloud className="h-4 w-4" />
                  Upload
                </NavLink>
                <NavLink to={`/admin/trips/${tripId}/ai`} className={navLinkClass}>
                  <ScanFace className="h-4 w-4" />
                  AI Review
                </NavLink>
                <NavLink to={`/admin/trips/${tripId}/participants`} className={navLinkClass}>
                  <Users className="h-4 w-4" />
                  Participants
                </NavLink>
              </>
            )}
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
        <div className="grid gap-6 lg:grid-cols-[230px_1fr] lg:gap-8">
          <aside className="hidden space-y-6 lg:block">
            <nav className="card space-y-1 p-2.5">
              <NavLink to="/admin" end className={navLinkClass}>
                <LayoutDashboard className="h-4 w-4" />
                All Trips
              </NavLink>
              <NavLink to="/admin/trips/new" className={navLinkClass}>
                <PlusCircle className="h-4 w-4" />
                Create New Trip
              </NavLink>
            </nav>

            {tripId && (
              <div className="card space-y-1 p-2.5">
                <div className="px-3 py-1.5">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-subtle">
                    Active Trip
                  </p>
                  {tripTitle && (
                    <p className="mt-0.5 truncate text-xs font-semibold text-ink">{tripTitle}</p>
                  )}
                </div>
                <NavLink to={`/admin/trips/${tripId}/upload`} className={navLinkClass}>
                  <UploadCloud className="h-4 w-4" />
                  Bulk Photo Upload
                </NavLink>
                <NavLink to={`/admin/trips/${tripId}/ai`} className={navLinkClass}>
                  <ScanFace className="h-4 w-4" />
                  AI Processing &amp; Review
                </NavLink>
                <NavLink to={`/admin/trips/${tripId}/participants`} className={navLinkClass}>
                  <Users className="h-4 w-4" />
                  Trip Participants
                </NavLink>
                <Link
                  to="/admin"
                  className="mt-1 flex items-center gap-2 border-t border-zinc-100 px-3.5 pt-2.5 pb-1.5 text-xs font-medium text-ink-subtle hover:text-ink"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Back to all trips
                </Link>
              </div>
            )}
          </aside>

          <main className="min-w-0">
            <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
              <div className="min-w-0">
                <h1 className="text-xl font-bold text-ink sm:text-2xl">{title}</h1>
                {subtitle && <p className="mt-1 text-sm text-ink-muted">{subtitle}</p>}
              </div>
              {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
            </div>
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
