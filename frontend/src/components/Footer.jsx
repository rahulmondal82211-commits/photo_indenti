import React from 'react';
import { Link } from 'react-router-dom';
import { BrandLogo } from './BrandLogo';
import { ShieldCheck } from 'lucide-react';

export function Footer() {
  return (
    <footer className="border-t border-zinc-200 bg-white">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-8 md:grid-cols-4">
          <div className="md:col-span-2">
            <BrandLogo />
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-ink-muted">
              AI-powered photo discovery for group trips, college tours, and milestone events. Every participant gets only the memories where they appear.
            </p>
            <div className="mt-4 inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-canvas px-3 py-1.5 text-xs font-medium text-ink-muted">
              <ShieldCheck className="h-3.5 w-3.5 text-accent" />
              Explicit biometric consent &amp; instant deletion
            </div>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-ink">Participants</h4>
            <ul className="mt-3 space-y-2.5 text-sm text-ink-muted">
              <li>
                <Link to="/join" className="hover:text-ink">
                  Join a Trip
                </Link>
              </li>
              <li>
                <Link to="/selfie" className="hover:text-ink">
                  Selfie Verification
                </Link>
              </li>
              <li>
                <Link to="/gallery" className="hover:text-ink">
                  My Personal Gallery
                </Link>
              </li>
              <li>
                <Link to="/downloads" className="hover:text-ink">
                  Download Center
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-ink">Photographers</h4>
            <ul className="mt-3 space-y-2.5 text-sm text-ink-muted">
              <li>
                <Link to="/admin/login" className="hover:text-ink">
                  Admin Login
                </Link>
              </li>
              <li>
                <Link to="/admin" className="hover:text-ink">
                  Admin Dashboard
                </Link>
              </li>
              <li>
                <Link to="/admin/trips/new" className="hover:text-ink">
                  Create New Trip
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-4 border-t border-zinc-100 pt-6 text-xs text-ink-subtle sm:flex-row">
          <p>© {new Date().getFullYear()} TripPix. Private biometric photo sharing.</p>
          <p>Built with OpenCV SFace AI &amp; Supabase Architecture</p>
        </div>
      </div>
    </footer>
  );
}
