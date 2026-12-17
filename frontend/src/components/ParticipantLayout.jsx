import React from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { BrandLogo } from './BrandLogo';
import { useAuth } from '../context/AuthContext';
import { Images, ScanFace, Download, UserPlus, LogOut } from 'lucide-react';

export function ParticipantLayout({ title, subtitle, actions, children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  const tabClass = ({ isActive }) =>
    `inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-xs sm:text-sm font-medium transition-colors ${
      isActive ? 'bg-accent-soft text-accent-dark' : 'text-ink-muted hover:bg-zinc-100 hover:text-ink'
    }`;

  return (
    <div className="min-h-screen bg-canvas">
      <header className="sticky top-0 z-30 border-b border-zinc-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <BrandLogo to="/gallery" />

          <nav className="hidden items-center gap-1 md:flex">
            <NavLink to="/gallery" className={tabClass}>
              <Images className="h-4 w-4" />
              My Gallery
            </NavLink>
            <NavLink to="/selfie" className={tabClass}>
              <ScanFace className="h-4 w-4" />
              Selfie Verification
            </NavLink>
            <NavLink to="/downloads" className={tabClass}>
              <Download className="h-4 w-4" />
              Download Center
            </NavLink>
            <NavLink to="/join" className={tabClass}>
              <UserPlus className="h-4 w-4" />
              Join Trip
            </NavLink>
          </nav>

          <div className="flex items-center gap-3">
            <span className="hidden text-xs font-medium text-ink-subtle sm:inline">
              {user?.name}
            </span>
            <button onClick={handleLogout} className="btn-ghost !px-3 !py-1.5 text-xs">
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
          </div>
        </div>

        {/* Mobile Nav */}
        <div className="flex items-center gap-1 overflow-x-auto border-t border-zinc-100 px-4 py-2 md:hidden">
          <NavLink to="/gallery" className={tabClass}>
            <Images className="h-4 w-4" />
            Gallery
          </NavLink>
          <NavLink to="/selfie" className={tabClass}>
            <ScanFace className="h-4 w-4" />
            Selfie
          </NavLink>
          <NavLink to="/downloads" className={tabClass}>
            <Download className="h-4 w-4" />
            Downloads
          </NavLink>
          <NavLink to="/join" className={tabClass}>
            <UserPlus className="h-4 w-4" />
            Join
          </NavLink>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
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
  );
}
