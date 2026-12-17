import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Loader2 } from 'lucide-react';

export function ProtectedRoute({ role, children }) {
  const { loading, isAuthenticated, user } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas">
        <div className="flex items-center gap-2.5 text-sm text-ink-muted">
          <Loader2 className="h-5 w-5 animate-spin text-accent" />
          Verifying session...
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    const target = role === 'admin' ? '/admin/login' : '/join';
    return <Navigate to={target} state={{ from: location.pathname }} replace />;
  }

  if (role && user?.role !== role) {
    return <Navigate to={user?.role === 'admin' ? '/admin' : '/gallery'} replace />;
  }

  return children;
}
