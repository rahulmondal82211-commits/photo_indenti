import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BrandLogo } from './BrandLogo';
import { useAuth } from '../context/AuthContext';
import { ArrowRight, LogOut, LayoutDashboard, Images, Menu, X } from 'lucide-react';

export function Navbar() {
  const { isAuthenticated, isAdmin, isParticipant, user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    setMobileOpen(false);
    navigate('/');
  };

  return (
    <header className="sticky top-0 z-40 border-b border-zinc-200/80 bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <BrandLogo />

        <nav className="hidden items-center gap-7 text-sm font-medium text-ink-muted md:flex">
          <a href="/#how-it-works" className="transition-colors hover:text-ink">
            How It Works
          </a>
          <a href="/#features" className="transition-colors hover:text-ink">
            Features
          </a>
          <a href="/#privacy" className="transition-colors hover:text-ink">
            Privacy
          </a>
        </nav>

        <div className="hidden items-center gap-2.5 sm:flex">
          {isAuthenticated ? (
            <>
              <span className="hidden text-xs font-medium text-ink-subtle lg:inline">
                {user?.name}
              </span>
              {isAdmin && (
                <Link to="/admin" className="btn-secondary !px-3.5 !py-2 text-xs sm:text-sm">
                  <LayoutDashboard className="h-4 w-4" />
                  Dashboard
                </Link>
              )}
              {isParticipant && (
                <Link to="/gallery" className="btn-secondary !px-3.5 !py-2 text-xs sm:text-sm">
                  <Images className="h-4 w-4" />
                  My Gallery
                </Link>
              )}
              <button onClick={handleLogout} className="btn-ghost !px-3 !py-2 text-xs sm:text-sm" title="Sign out">
                <LogOut className="h-4 w-4" />
                <span>Sign out</span>
              </button>
            </>
          ) : (
            <>
              <Link to="/admin/login" className="btn-ghost text-xs sm:text-sm">
                Photographer Login
              </Link>
              <Link to="/join" className="btn-primary !px-4 !py-2 text-xs sm:text-sm">
                Join a Trip
                <ArrowRight className="h-4 w-4" />
              </Link>
            </>
          )}
        </div>

        {/* Mobile Actions + Menu Toggle */}
        <div className="flex items-center gap-2 sm:hidden">
          {!isAuthenticated && (
            <Link to="/join" className="btn-primary !px-3 !py-1.5 text-xs">
              Join
            </Link>
          )}
          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-200 bg-white text-ink hover:bg-zinc-50"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Dropdown Drawer */}
      {mobileOpen && (
        <div className="border-t border-zinc-200/80 bg-white px-4 py-4 sm:hidden">
          <nav className="flex flex-col space-y-1 text-sm font-medium text-ink-muted">
            <a
              href="/#how-it-works"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 hover:bg-zinc-50 hover:text-ink"
            >
              How It Works
            </a>
            <a
              href="/#features"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 hover:bg-zinc-50 hover:text-ink"
            >
              Features
            </a>
            <a
              href="/#privacy"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 hover:bg-zinc-50 hover:text-ink"
            >
              Privacy
            </a>
          </nav>

          <div className="mt-3 flex flex-col gap-2 border-t border-zinc-100 pt-3">
            {isAuthenticated ? (
              <>
                <p className="px-1 text-xs text-ink-subtle">Signed in as {user?.name}</p>
                {isAdmin && (
                  <Link
                    to="/admin"
                    onClick={() => setMobileOpen(false)}
                    className="btn-secondary w-full justify-center"
                  >
                    <LayoutDashboard className="h-4 w-4" />
                    Photographer Dashboard
                  </Link>
                )}
                {isParticipant && (
                  <Link
                    to="/gallery"
                    onClick={() => setMobileOpen(false)}
                    className="btn-secondary w-full justify-center"
                  >
                    <Images className="h-4 w-4" />
                    My Personal Gallery
                  </Link>
                )}
                <button onClick={handleLogout} className="btn-ghost w-full justify-center">
                  <LogOut className="h-4 w-4" />
                  Sign out
                </button>
              </>
            ) : (
              <>
                <Link
                  to="/admin/login"
                  onClick={() => setMobileOpen(false)}
                  className="btn-secondary w-full justify-center"
                >
                  Photographer / Admin Login
                </Link>
                <Link
                  to="/join"
                  onClick={() => setMobileOpen(false)}
                  className="btn-primary w-full justify-center"
                >
                  Join a Trip
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
