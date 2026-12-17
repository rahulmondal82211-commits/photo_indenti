import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ParticipantLayout } from '../components/ParticipantLayout';
import { EmptyState } from '../components/EmptyState';
import { useAuth } from '../context/AuthContext';
import { api, resolveMediaUrl } from '../lib/api';
import {
  Download,
  FileArchive,
  Trash2,
  ShieldAlert,
  AlertCircle,
  Loader2,
  CheckSquare,
  Square,
  Images,
  CheckCircle2,
} from 'lucide-react';

export function DownloadCenterPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { logout } = useAuth();

  const [trips, setTrips] = useState([]);
  const [selectedTripId, setSelectedTripId] = useState(searchParams.get('tripId') || '');
  const [data, setData] = useState(null);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [loading, setLoading] = useState(true);
  const [zipLoading, setZipLoading] = useState(false);
  const [downloadState, setDownloadState] = useState(null);
  const [error, setError] = useState('');
  const [statusMsg, setStatusMsg] = useState('');

  useEffect(() => {
    const init = async () => {
      try {
        const res = await api.listMyTrips();
        const list = res.trips || [];
        setTrips(list);
        if (list.length > 0) {
          const initial =
            list.find((t) => t.id === searchParams.get('tripId'))?.id || list[0].id;
          setSelectedTripId(initial);
        }
      } catch (err) {
        setError(err.message || 'Failed to load trips');
      } finally {
        setLoading(false);
      }
    };
    init();
  }, []);

  const loadDownloads = async (tripId) => {
    if (!tripId) return;
    setError('');
    try {
      const res = await api.getDownloadCenter(tripId);
      setData(res);
      setSelectedIds(new Set((res.photos || []).map((p) => p.id)));
    } catch (err) {
      setError(err.message || 'Failed to load downloads');
    }
  };

  useEffect(() => {
    if (selectedTripId) {
      loadDownloads(selectedTripId);
    }
  }, [selectedTripId]);

  const photos = data?.photos || [];

  const toggleOne = (id) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAll = () => {
    if (selectedIds.size === photos.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(photos.map((p) => p.id)));
    }
  };

  const handleDownloadZip = async (overrideIds = null) => {
    const targetIds = overrideIds || Array.from(selectedIds);
    if (targetIds.length === 0) return;
    setZipLoading(true);
    setError('');
    setStatusMsg('');
    setDownloadState({ label: `Preparing ZIP (${targetIds.length} photos)...`, percent: 0 });
    try {
      const blob = await api.downloadZipBlob(selectedTripId, targetIds, ({ percent }) => {
        setDownloadState({
          label: `Downloading ZIP (${targetIds.length} photos)...`,
          percent: percent ?? 60,
        });
      });
      const slug = (data?.trip?.title || 'trippix-memories')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-');
      api.triggerBlobDownload(blob, `${slug}-photos.zip`);
      setStatusMsg(`Downloaded ZIP archive with ${targetIds.length} photo(s).`);
    } catch (err) {
      setError(err.message || 'ZIP download failed');
    } finally {
      setZipLoading(false);
      setDownloadState(null);
    }
  };

  const handleDownloadSingle = async (photo) => {
    setError('');
    setDownloadState({ label: `Downloading ${photo.original_filename}...`, percent: 0 });
    try {
      const blob = await api.downloadPhotoBlob(selectedTripId, photo.id, ({ percent }) => {
        setDownloadState({
          label: `Downloading ${photo.original_filename}...`,
          percent: percent ?? 60,
        });
      });
      api.triggerBlobDownload(blob, photo.original_filename);
    } catch (err) {
      setError(err.message || 'Photo download failed');
    } finally {
      setDownloadState(null);
    }
  };

  const handleDeleteFaceData = async () => {
    if (
      !window.confirm(
        'Permanently delete your facial embedding and matched gallery for this trip?'
      )
    ) {
      return;
    }
    try {
      await api.deleteFaceData(selectedTripId);
      setStatusMsg('Biometric face data deleted for this trip.');
      await loadDownloads(selectedTripId);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDeleteAccount = async () => {
    if (
      !window.confirm(
        'Permanently delete your entire TripPix participant account, all facial embeddings, and all trip memberships? This cannot be undone.'
      )
    ) {
      return;
    }
    try {
      await api.deleteAccount();
      logout();
      navigate('/');
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <ParticipantLayout
      title="Download Center & Privacy"
      subtitle="Export all your matched photos in a single ZIP archive or manage your biometric data."
      actions={
        <Link to="/gallery" className="btn-secondary">
          <Images className="h-4 w-4" />
          Back to Gallery
        </Link>
      }
    >
      {error && (
        <div className="mb-6 flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {statusMsg && (
        <div className="mb-6 flex items-center gap-2.5 rounded-xl border border-accent-border bg-accent-soft px-4 py-3 text-sm text-accent-dark">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}

      {loading ? (
        <div className="card flex items-center justify-center py-16 text-sm text-ink-muted">
          <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
          Loading download center...
        </div>
      ) : trips.length === 0 ? (
        <EmptyState
          icon={FileArchive}
          title="No trips joined yet"
          description="Join a trip and verify your selfie to unlock your personal download center."
          action={
            <Link to="/join" className="btn-primary">
              Join a Trip
            </Link>
          }
        />
      ) : (
        <div className="grid gap-8 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-8">
            <div className="card flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center sm:p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <select
                  value={selectedTripId}
                  onChange={(e) => {
                    setSelectedTripId(e.target.value);
                    setSearchParams({ tripId: e.target.value });
                  }}
                  className="input-field w-full sm:!w-auto sm:min-w-[220px]"
                >
                  {trips.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title} ({t.trip_code})
                    </option>
                  ))}
                </select>
                {photos.length > 0 && (
                  <button type="button" onClick={toggleAll} className="btn-ghost text-xs">
                    {selectedIds.size === photos.length ? (
                      <>
                        <CheckSquare className="h-4 w-4 text-accent" />
                        Deselect All
                      </>
                    ) : (
                      <>
                        <Square className="h-4 w-4" />
                        Select All ({photos.length})
                      </>
                    )}
                  </button>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                {photos.length > 0 && (
                  <button
                    type="button"
                    disabled={zipLoading || Boolean(downloadState)}
                    onClick={() => handleDownloadZip(photos.map((p) => p.id))}
                    className="btn-secondary w-full shrink-0 sm:w-auto"
                  >
                    <FileArchive className="h-4 w-4" />
                    Download All ({photos.length})
                  </button>
                )}
                <button
                  type="button"
                  disabled={zipLoading || Boolean(downloadState) || selectedIds.size === 0}
                  onClick={() => handleDownloadZip()}
                  className="btn-primary w-full shrink-0 sm:w-auto"
                >
                  {zipLoading ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Building ZIP...
                    </>
                  ) : (
                    <>
                      <FileArchive className="h-4 w-4" />
                      Download Selected ({selectedIds.size})
                    </>
                  )}
                </button>
              </div>
            </div>

            {downloadState && (
              <div className="card p-4">
                <div className="mb-1.5 flex items-center justify-between text-xs font-medium text-ink">
                  <span>{downloadState.label}</span>
                  <span>{downloadState.percent}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-200">
                  <div
                    className="h-full rounded-full bg-accent transition-all duration-150"
                    style={{ width: `${downloadState.percent}%` }}
                  />
                </div>
              </div>
            )}

            {photos.length === 0 ? (
              <EmptyState
                icon={Download}
                title="No matched photos ready for download"
                description="Verify your selfie or wait for the photographer to process this trip album."
                action={
                  <Link to="/selfie" className="btn-primary">
                    Go to Selfie Verification
                  </Link>
                }
              />
            ) : (
              <div className="card divide-y divide-zinc-100">
                {photos.map((photo) => {
                  const checked = selectedIds.has(photo.id);
                  return (
                    <div
                      key={photo.id}
                      className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:flex-nowrap sm:gap-4 sm:px-5"
                    >
                      <div className="flex min-w-0 flex-1 items-center gap-3">
                        <button
                          type="button"
                          onClick={() => toggleOne(photo.id)}
                          className="text-ink-muted hover:text-ink"
                        >
                          {checked ? (
                            <CheckSquare className="h-5 w-5 text-accent" />
                          ) : (
                            <Square className="h-5 w-5" />
                          )}
                        </button>
                        <img
                          src={resolveMediaUrl(photo.signed_url)}
                          alt={photo.original_filename}
                          className="h-12 w-16 rounded-lg object-cover bg-zinc-100"
                        />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-ink">
                            {photo.original_filename}
                          </p>
                          <p className="text-xs text-ink-subtle">
                            {photo.width}×{photo.height} ·{' '}
                            {(photo.size_bytes / (1024 * 1024)).toFixed(2)} MB
                          </p>
                        </div>
                      </div>

                      <button
                        type="button"
                        disabled={Boolean(downloadState)}
                        onClick={() => handleDownloadSingle(photo)}
                        className="btn-secondary w-full shrink-0 !px-3.5 !py-2 text-xs sm:w-auto"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Privacy & Data Deletion Panel */}
          <div className="lg:col-span-4">
            <div className="card p-6">
              <div className="flex items-center gap-2 text-ink">
                <ShieldAlert className="h-5 w-5 text-accent" />
                <h2 className="font-display text-base font-bold">Biometric Privacy Controls</h2>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-ink-muted">
                You remain in complete control of your facial embedding and personal information. Deletion takes effect immediately across our database.
              </p>

              <div className="mt-5 space-y-3">
                <button
                  type="button"
                  onClick={handleDeleteFaceData}
                  className="btn-secondary w-full justify-start text-xs text-red-700 hover:border-red-200 hover:bg-red-50"
                >
                  <Trash2 className="h-4 w-4" />
                  Delete Face Data for This Trip
                </button>
                <button
                  type="button"
                  onClick={handleDeleteAccount}
                  className="btn-danger w-full justify-start text-xs"
                >
                  <Trash2 className="h-4 w-4" />
                  Delete My Account &amp; All Personal Data
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </ParticipantLayout>
  );
}
