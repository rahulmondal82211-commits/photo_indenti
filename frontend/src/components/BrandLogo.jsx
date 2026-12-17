import React from 'react';
import { Link } from 'react-router-dom';
import { Camera } from 'lucide-react';

export function BrandLogo({ to = '/' }) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5 group">
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-ink text-white shadow-sm transition-transform duration-150 group-hover:scale-[1.03]">
        <Camera className="h-4.5 w-4.5" strokeWidth={2} />
      </span>
      <span className="font-display text-lg font-bold tracking-tight text-ink">
        Trip<span className="text-accent">Pix</span>
      </span>
    </Link>
  );
}
