import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AdminLayout } from '../components/AdminLayout';
import { EmptyState } from '../components/EmptyState';
import { api, resolveMediaUrl } from '../lib/api';
import {
  Plus,
  UploadCloud,
  ScanFace,
  Users,
  Trash2,
  Copy,
  Check,
  RefreshCw,
  FolderOpen,
  Calendar,
  MapPin,
  Loader2,
  AlertCircle,
} from 'lucide-react';

export function AdminDashboardPage() {
  const [trips, setTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [copiedId, setCopiedId] = useState('');
  const [copiedCodeId, setCopiedCodeId] = useState('');
  const [busyId, setBusyId] = useState('');

  const loadTrips = async () => {
    setError('');
    try {
      const data = await api.listTrips();
      setTrips(data.trips || []);
    } catch (err) {
      setError(err.message || 'Failed to load trips');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTrips();
  }, []);

  const copyInviteLink = async (trip) => {
    const url = `${window.location.origin}/join/${trip.trip_code}`;
    await navigator.clipboard.writeText(url);
    setCopiedId(trip.id);
    setTimeout(() => setCopiedId(''), 2000);
  };

  const copyTripCode = async (trip) => {
    await navigator.clipboard.writeText(trip.trip_code);
    setCopiedCodeId(trip.id);
    setTimeout(() => setCopiedCodeId(''), 2000);
  };

  const handleRegenerateCode = async (tripId) => {
    setBusyId(tripId);
    try {
      const res = await api.regenerateTripCode(tripId);
      setTrips((prev) => prev.map((t) => (t.id === tripId ? res.trip : t)));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId('');
    }
  };

  const handleDeleteTrip = async (trip) => {
    if (!window.confirm(`Delete "${trip.title}" and all its photos, embeddings, and matches?`)) {
      return;
    }
    setBusyId(trip.id);
    try {
      await api.deleteTrip(trip.id);
      setTrips((prev) => prev.filter((t) => t.id !== trip.id));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId('');
    }
  };

  const totals = trips.reduce(
    (acc, t) => ({
      photos: acc.photos + (t.photo_count || 0),
      processed: acc.processed + (t.processed_photos || 0),
      participants: acc.participants + (t.participant_count || 0),
      uncertain: acc.uncertain + (t.uncertain_count || 0),
      failedJobs: acc.failedJobs + (t.ai_status === 'failed' || (t.failed_photos || 0) > 0 ? 1 : 0),
    }),
    { photos: 0, processed: 0, participants: 0, uncertain: 0, failedJobs: 0 }
  );

  return (
    <AdminLayout
      title="Trip Albums"
      subtitle="Create trips, upload group photographs, and manage participant discovery."
      actions={
        <Link to="/admin/trips/new" className="btn-primary">
          <Plus className="h-4 w-4" />
          Create New Trip
        </Link>
      }
    >
      {/* Summary Stats */}
      <div className="mb-8 grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 lg:grid-cols-5">
        {[
          { label: 'Uploaded Photos', value: totals.photos },
          { label: 'Processed Photos', value: totals.processed },
          { label: 'Participants', value: totals.participants },
          { label: 'Pending Reviews', value: totals.uncertain },
          { label: 'Failed Jobs', value: totals.failedJobs, alert: totals.failedJobs > 0 },
        ].map((stat) => (
          <div
            key={stat.label}
            className={`card p-4 sm:p-5 ${stat.alert ? 'border-red-200 bg-red-50/40' : ''}`}
          >
            <p className="text-[11px] font-medium uppercase tracking-wider text-ink-subtle sm:text-xs">
              {stat.label}
            </p>
            <p
              className={`mt-1.5 font-display text-xl font-bold sm:mt-2 sm:text-2xl ${
                stat.alert ? 'text-red-700' : 'text-ink'
              }`}
            >
              {stat.value}
            </p>
          </div>
        ))}
      </div>

      {error && (
        <div className="mb-6 flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="card flex items-center justify-center py-16 text-sm text-ink-muted">
          <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
          Loading your trips...
        </div>
      ) : trips.length === 0 ? (
        <EmptyState
          icon={FolderOpen}
          title="No trip albums yet"
          description="Create your first trip album to generate a private invite code and start uploading group photographs."
          action={
            <Link to="/admin/trips/new" className="btn-primary">
              <Plus className="h-4 w-4" />
              Create New Trip
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          {trips.map((trip) => (
            <div key={trip.id} className="card p-6 transition-shadow hover:shadow-elevated">
              <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h2 className="font-display text-lg font-bold text-ink">{trip.title}</h2>
                    <button
                      type="button"
                      onClick={() => copyTripCode(trip)}
                      title="Copy trip code"
                      className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-canvas px-2.5 py-0.5 font-mono text-xs font-semibold text-ink transition-colors hover:border-accent"
                    >
                      {trip.trip_code}
                      {copiedCodeId === trip.id ? (
                        <Check className="h-3 w-3 text-accent" />
                      ) : (
                        <Copy className="h-3 w-3 text-ink-subtle" />
                      )}
                    </button>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        trip.ai_status === 'completed'
                          ? 'bg-accent-soft text-accent-dark'
                          : trip.ai_status === 'processing'
                          ? 'bg-amber-50 text-amber-700'
                          : trip.ai_status === 'failed'
                          ? 'bg-red-50 text-red-700'
                          : 'bg-zinc-100 text-ink-muted'
                      }`}
                    >
                      AI: {trip.ai_status}
                    </span>
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-ink-muted">
                    {trip.destination && (
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="h-3.5 w-3.5" />
                        {trip.destination}
                      </span>
                    )}
                    {(trip.start_date || trip.end_date) && (
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="h-3.5 w-3.5" />
                        {trip.start_date || '—'} to {trip.end_date || '—'}
                      </span>
                    )}
                    <span>{trip.photo_count || 0} photos</span>
                    <span>{trip.processed_photos || 0} processed</span>
                    <span>{trip.faces_count || 0} faces indexed</span>
                    <span>{trip.participant_count || 0} participants</span>
                    {(trip.failed_photos || 0) > 0 && (
                      <span className="font-medium text-red-600">
                        {trip.failed_photos} failed
                      </span>
                    )}
                  </div>
                </div>

                {/* Invite Link Actions */}
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => copyInviteLink(trip)}
                    className="btn-secondary !px-3 !py-2 text-xs"
                  >
                    {copiedId === trip.id ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-accent" />
                        Copied Link
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" />
                        Copy Invite Link
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    disabled={busyId === trip.id}
                    onClick={() => handleRegenerateCode(trip.id)}
                    title="Regenerate trip access code"
                    className="btn-ghost !px-2.5 !py-2 text-xs"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${busyId === trip.id ? 'animate-spin' : ''}`} />
                  </button>
                </div>
              </div>

              {trip.recent_photos?.length > 0 && (
                <div className="mt-4 grid grid-cols-4 gap-2 sm:flex sm:items-center sm:gap-2.5">
                  {trip.recent_photos.map((photo) => (
                    <Link
                      key={photo.id}
                      to={`/admin/trips/${trip.id}/upload`}
                      title={photo.original_filename}
                      className="group relative aspect-[4/3] overflow-hidden rounded-xl border border-zinc-200 bg-zinc-100 sm:h-16 sm:w-24"
                    >
                      <img
                        src={resolveMediaUrl(photo.signed_url)}
                        alt={photo.original_filename}
                        loading="lazy"
                        className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-105"
                      />
                    </Link>
                  ))}
                  {trip.photo_count > trip.recent_photos.length && (
                    <Link
                      to={`/admin/trips/${trip.id}/upload`}
                      className="col-span-4 flex items-center justify-center rounded-xl border border-dashed border-zinc-300 bg-canvas px-3 py-2 text-xs font-medium text-ink-muted hover:border-accent hover:text-ink sm:h-16 sm:px-4"
                    >
                      +{trip.photo_count - trip.recent_photos.length} more
                    </Link>
                  )}
                </div>
              )}

              <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-zinc-100 pt-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/admin/trips/${trip.id}/upload`}
                    className="btn-secondary !px-3.5 !py-2 text-xs"
                  >
                    <UploadCloud className="h-3.5 w-3.5" />
                    Bulk Upload
                  </Link>
                  <Link
                    to={`/admin/trips/${trip.id}/ai`}
                    className="btn-secondary !px-3.5 !py-2 text-xs"
                  >
                    <ScanFace className="h-3.5 w-3.5" />
                    AI Processing
                    {trip.uncertain_count > 0 && (
                      <span className="ml-1 rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800">
                        {trip.uncertain_count}
                      </span>
                    )}
                  </Link>
                  <Link
                    to={`/admin/trips/${trip.id}/participants`}
                    className="btn-secondary !px-3.5 !py-2 text-xs"
                  >
                    <Users className="h-3.5 w-3.5" />
                    Participants
                  </Link>
                </div>

                <button
                  type="button"
                  disabled={busyId === trip.id}
                  onClick={() => handleDeleteTrip(trip)}
                  className="btn-ghost !px-3 !py-2 text-xs text-red-600 hover:bg-red-50 hover:text-red-700"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete Trip
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </AdminLayout>
  );
}
