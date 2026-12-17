import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ParticipantLayout } from '../components/ParticipantLayout';
import { api, resolveMediaUrl } from '../lib/api';
import {
  ArrowLeft,
  Download,
  Flag,
  AlertCircle,
  Loader2,
  CheckCircle2,
  Users,
  Maximize2,
} from 'lucide-react';

export function PhotoPreviewPage() {
  const { photoId } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [tripId, setTripId] = useState(searchParams.get('tripId') || '');
  const [photo, setPhoto] = useState(null);
  const [trip, setTrip] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [showReport, setShowReport] = useState(false);
  const [reason, setReason] = useState('');
  const [reporting, setReporting] = useState(false);
  const [reportedDone, setReportedDone] = useState(false);
  const [downloadPercent, setDownloadPercent] = useState(null);

  useEffect(() => {
    const queryTripId = searchParams.get('tripId') || '';
    setLoading(true);
    setShowReport(false);
    setReason('');
    setReportedDone(false);

    const load = async () => {
      setError('');
      try {
        let resolvedTripId = queryTripId || tripId;
        if (!resolvedTripId) {
          const myTrips = await api.listMyTrips();
          resolvedTripId = myTrips.trips?.[0]?.id || '';
        }
        if (resolvedTripId !== tripId) {
          setTripId(resolvedTripId);
        }
        if (!resolvedTripId) {
          setError('No trip found for this photo.');
          setLoading(false);
          return;
        }
        const res = await api.getPhotoDetail(resolvedTripId, photoId);
        setPhoto(res.photo);
        setTrip(res.trip);
      } catch (err) {
        setError(err.message || 'Unable to load photo preview');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [photoId, searchParams]);

  const handleReportSubmit = async (e) => {
    e.preventDefault();
    setReporting(true);
    setError('');
    try {
      await api.reportIncorrectMatch(tripId, photoId, reason || 'Not me in this photo');
      setReportedDone(true);
      setTimeout(() => {
        navigate(`/gallery?tripId=${tripId}`);
      }, 1500);
    } catch (err) {
      setError(err.message || 'Failed to submit report');
    } finally {
      setReporting(false);
    }
  };

  const handleDownloadFull = async () => {
    if (!photo || !tripId) return;
    setError('');
    setDownloadPercent(0);
    try {
      const blob = await api.downloadPhotoBlob(tripId, photo.id, ({ percent }) => {
        setDownloadPercent(percent ?? 60);
      });
      api.triggerBlobDownload(blob, photo.original_filename);
    } catch (err) {
      setError(err.message || 'Download failed');
    } finally {
      setDownloadPercent(null);
    }
  };

  return (
    <ParticipantLayout
      title={photo?.original_filename || 'Photo Preview'}
      subtitle={trip ? `${trip.title} · ${trip.destination || trip.trip_code}` : ''}
      actions={
        <Link to={`/gallery${tripId ? `?tripId=${tripId}` : ''}`} className="btn-secondary">
          <ArrowLeft className="h-4 w-4" />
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

      {loading ? (
        <div className="card flex items-center justify-center py-20 text-sm text-ink-muted">
          <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
          Loading high-resolution preview...
        </div>
      ) : reportedDone ? (
        <div className="card p-10 text-center">
          <CheckCircle2 className="mx-auto h-10 w-10 text-accent" />
          <h2 className="mt-3 font-display text-lg font-bold text-ink">
            Match Reported &amp; Removed
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            This photo has been removed from your gallery and flagged for the photographer. Returning to your gallery...
          </p>
        </div>
      ) : photo ? (
        <div className="grid gap-8 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <div className="card overflow-hidden bg-zinc-950 p-2 sm:p-4">
              <img
                src={resolveMediaUrl(photo.signed_url)}
                alt={photo.original_filename}
                className="mx-auto max-h-[72vh] w-full rounded-xl object-contain"
              />
            </div>
          </div>

          <div className="space-y-5 lg:col-span-4">
            <div className="card p-6">
              <h2 className="font-display text-base font-bold text-ink">Photo Details</h2>
              <dl className="mt-4 space-y-3 text-sm">
                {trip?.title && (
                  <div className="flex justify-between gap-4">
                    <dt className="text-ink-subtle">Trip</dt>
                    <dd className="truncate font-medium text-ink">{trip.title}</dd>
                  </div>
                )}
                <div className="flex justify-between gap-4">
                  <dt className="text-ink-subtle">Filename</dt>
                  <dd className="truncate font-medium text-ink">{photo.original_filename}</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-ink-subtle">Uploaded</dt>
                  <dd className="font-medium text-ink">
                    {photo.uploaded_at ? new Date(photo.uploaded_at).toLocaleDateString() : '—'}
                  </dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-ink-subtle">Resolution</dt>
                  <dd className="inline-flex items-center gap-1 font-medium text-ink">
                    <Maximize2 className="h-3.5 w-3.5 text-ink-subtle" />
                    {photo.width} × {photo.height}
                  </dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-ink-subtle">File Size</dt>
                  <dd className="font-medium text-ink">
                    {(photo.size_bytes / (1024 * 1024)).toFixed(2)} MB
                  </dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-ink-subtle">People Detected</dt>
                  <dd className="inline-flex items-center gap-1 font-medium text-ink">
                    <Users className="h-3.5 w-3.5 text-ink-subtle" />
                    {photo.faces_detected}
                  </dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-ink-subtle">AI Match Confidence</dt>
                  <dd className="rounded-md bg-accent-soft px-2 py-0.5 font-mono text-xs font-semibold text-accent-dark">
                    {(photo.similarity * 100).toFixed(1)}%
                  </dd>
                </div>
              </dl>

              <div className="mt-6 space-y-2.5">
                {downloadPercent !== null && (
                  <div className="rounded-xl border border-zinc-200 bg-canvas p-3">
                    <div className="mb-1 flex justify-between text-xs font-medium text-ink">
                      <span>Downloading photo...</span>
                      <span>{downloadPercent}%</span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200">
                      <div
                        className="h-full rounded-full bg-accent transition-all duration-150"
                        style={{ width: `${downloadPercent}%` }}
                      />
                    </div>
                  </div>
                )}

                <button
                  type="button"
                  disabled={downloadPercent !== null}
                  onClick={handleDownloadFull}
                  className="btn-primary w-full py-3"
                >
                  {downloadPercent !== null ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Download className="h-4 w-4" />
                  )}
                  Download Full Resolution
                </button>

                <button
                  type="button"
                  onClick={() => setShowReport((v) => !v)}
                  className="btn-secondary w-full"
                >
                  <Flag className="h-4 w-4 text-red-600" />
                  Report Incorrect Match
                </button>
              </div>

              {showReport && (
                <form
                  onSubmit={handleReportSubmit}
                  className="mt-4 rounded-xl border border-zinc-200 bg-canvas p-4"
                >
                  <label className="label-text">Reason (optional)</label>
                  <textarea
                    rows={2}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="e.g. Lookalike / not me"
                    className="input-field resize-none text-xs"
                  />
                  <button
                    type="submit"
                    disabled={reporting}
                    className="btn-danger mt-3 w-full py-2 text-xs"
                  >
                    {reporting ? 'Submitting...' : 'Confirm & Remove from My Gallery'}
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </ParticipantLayout>
  );
}
