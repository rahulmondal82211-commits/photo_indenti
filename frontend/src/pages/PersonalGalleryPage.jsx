import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ParticipantLayout } from '../components/ParticipantLayout';
import { EmptyState } from '../components/EmptyState';
import { api, resolveMediaUrl } from '../lib/api';
import {
  Images,
  Download,
  FileArchive,
  ScanFace,
  Eye,
  AlertCircle,
  Loader2,
  Flag,
  Trash2,
  ShieldCheck,
  Calendar,
} from 'lucide-react';

const PAGE_SIZE = 12;

export function PersonalGalleryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [trips, setTrips] = useState([]);
  const [selectedTripId, setSelectedTripId] = useState(searchParams.get('tripId') || '');
  const [galleryData, setGalleryData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [galleryLoading, setGalleryLoading] = useState(false);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);

  const [downloadState, setDownloadState] = useState(null); // { label, percent }
  const [error, setError] = useState('');
  const [actionMsg, setActionMsg] = useState('');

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
        setError(err.message || 'Failed to load your trips');
      } finally {
        setLoading(false);
      }
    };
    init();
  }, []);

  const loadGallery = async (tripId) => {
    if (!tripId) return;
    setGalleryLoading(true);
    setVisibleCount(PAGE_SIZE);
    setError('');
    try {
      const res = await api.getPersonalGallery(tripId);
      setGalleryData(res);
    } catch (err) {
      setError(err.message || 'Failed to load personal gallery');
    } finally {
      setGalleryLoading(false);
    }
  };

  useEffect(() => {
    if (selectedTripId) {
      loadGallery(selectedTripId);
    }
  }, [selectedTripId]);

  const handleDownloadAll = async () => {
    if (!selectedTripId || photos.length === 0) return;
    setError('');
    setDownloadState({ label: `Preparing ZIP (${photos.length} photos)...`, percent: 0 });
    try {
      const blob = await api.downloadZipBlob(selectedTripId, null, ({ percent }) => {
        setDownloadState({
          label: `Downloading ZIP archive (${photos.length} photos)...`,
          percent: percent ?? 60,
        });
      });
      const slug = (galleryData?.trip?.title || 'trippix-memories')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-');
      api.triggerBlobDownload(blob, `${slug}-photos.zip`);
      setActionMsg(`Downloaded ZIP archive with ${photos.length} matched photo(s).`);
    } catch (err) {
      setError(err.message || 'Failed to download ZIP archive');
    } finally {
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
      setError(err.message || 'Download failed');
    } finally {
      setDownloadState(null);
    }
  };

  const handleReportQuick = async (photoId) => {
    const reason = window.prompt(
      'Why is this match incorrect? (Optional, e.g. "That is someone else")',
      'Not me in this photo'
    );
    if (reason === null) return;
    try {
      await api.reportIncorrectMatch(selectedTripId, photoId, reason);
      setActionMsg('Reported incorrect match and removed it from your gallery.');
      setGalleryData((prev) =>
        prev
          ? { ...prev, photos: prev.photos.filter((p) => p.id !== photoId) }
          : prev
      );
    } catch (err) {
      setError(err.message || 'Failed to report match');
    }
  };

  const handleDeleteFaceData = async () => {
    if (
      !window.confirm(
        'Withdraw consent, delete your facial embedding, and clear all matched photos for this trip? You can re-verify anytime.'
      )
    ) {
      return;
    }
    try {
      await api.deleteFaceData(selectedTripId);
      setActionMsg('Your consent has been withdrawn and facial data permanently erased for this trip.');
      await loadGallery(selectedTripId);
    } catch (err) {
      setError(err.message || 'Failed to delete face data');
    }
  };

  const photos = galleryData?.photos || [];
  const visiblePhotos = photos.slice(0, visibleCount);
  const participant = galleryData?.participant;
  const tripName = galleryData?.trip?.title || '';

  return (
    <ParticipantLayout
      title="My Personal Gallery"
      subtitle="Only photographs verified by AI to contain you appear here."
      actions={
        selectedTripId && (
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/selfie" className="btn-secondary">
              <ScanFace className="h-4 w-4" />
              {participant?.selfie_verified ? 'Update Selfie' : 'Verify Selfie'}
            </Link>
            {photos.length > 0 && (
              <button
                type="button"
                disabled={Boolean(downloadState)}
                onClick={handleDownloadAll}
                className="btn-primary"
              >
                {downloadState ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <FileArchive className="h-4 w-4" />
                )}
                Download All ({photos.length})
              </button>
            )}
            <Link to={`/downloads?tripId=${selectedTripId}`} className="btn-secondary">
              <Download className="h-4 w-4" />
              Download Center
            </Link>
          </div>
        )
      }
    >
      {error && (
        <div className="mb-6 flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {actionMsg && (
        <div className="mb-6 flex items-center gap-2.5 rounded-xl border border-accent-border bg-accent-soft px-4 py-3 text-sm text-accent-dark">
          <ShieldCheck className="h-4 w-4 shrink-0" />
          <span>{actionMsg}</span>
        </div>
      )}

      {downloadState && (
        <div className="card mb-6 p-4">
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

      {loading ? (
        <div className="card flex items-center justify-center py-16 text-sm text-ink-muted">
          <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
          Loading your trips...
        </div>
      ) : trips.length === 0 ? (
        <EmptyState
          icon={Images}
          title="No trip albums joined"
          description="Enter a photographer's trip code to join a trip and unlock your personalized AI photo gallery."
          action={
            <Link to="/join" className="btn-primary">
              Join a Trip
            </Link>
          }
        />
      ) : (
        <>
          {/* Trip Bar */}
          <div className="card mb-6 flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
              <label className="text-xs font-semibold uppercase tracking-wider text-ink-subtle">
                Trip:
              </label>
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
            </div>

            {participant?.selfie_verified && (
              <button
                type="button"
                onClick={handleDeleteFaceData}
                className="btn-ghost text-xs text-red-600 hover:bg-red-50 hover:text-red-700"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Withdraw Consent &amp; Delete Face Data
              </button>
            )}
          </div>

          {galleryLoading ? (
            <div className="card flex items-center justify-center py-16 text-sm text-ink-muted">
              <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
              Loading your matched photos...
            </div>
          ) : !participant?.selfie_verified ? (
            <EmptyState
              icon={ScanFace}
              title="Selfie verification required"
              description="Upload or capture one quick selfie so AI can locate your photos in this trip album."
              action={
                <Link
                  to={`/trip/${galleryData?.trip?.trip_code || ''}/selfie`}
                  className="btn-primary"
                >
                  <ScanFace className="h-4 w-4" />
                  Verify Selfie Now
                </Link>
              }
            />
          ) : photos.length === 0 ? (
            <EmptyState
              icon={Images}
              title="No matched photos found yet"
              description="Either the photographer is still uploading and running AI processing, or no confident matches were found yet. You can also try updating your selfie in clearer lighting."
              action={
                <Link to="/selfie" className="btn-secondary">
                  Try Another Selfie
                </Link>
              }
            />
          ) : (
            <>
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
                {visiblePhotos.map((photo) => (
                  <div
                    key={photo.id}
                    className="card group overflow-hidden transition-shadow hover:shadow-elevated"
                  >
                    <Link
                      to={`/gallery/photo/${photo.id}?tripId=${selectedTripId}`}
                      className="relative block aspect-[4/3] overflow-hidden bg-zinc-100"
                    >
                      <img
                        src={resolveMediaUrl(photo.signed_url)}
                        alt={photo.original_filename}
                        loading="lazy"
                        className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                      />
                      <span className="absolute top-2.5 left-2.5 rounded-full bg-black/65 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur-sm">
                        {(photo.confidence_percent ?? photo.similarity * 100).toFixed(0)}% match
                      </span>
                    </Link>

                    <div className="px-3.5 py-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-xs font-semibold text-ink">
                            {photo.original_filename}
                          </p>
                          <p className="truncate text-[11px] font-medium text-accent-dark">
                            {tripName}
                          </p>
                        </div>

                        <div className="flex shrink-0 items-center gap-0.5">
                          <Link
                            to={`/gallery/photo/${photo.id}?tripId=${selectedTripId}`}
                            title="Preview"
                            className="rounded-lg p-1.5 text-ink-muted hover:bg-zinc-100 hover:text-ink"
                          >
                            <Eye className="h-4 w-4" />
                          </Link>
                          <button
                            type="button"
                            disabled={Boolean(downloadState)}
                            onClick={() => handleDownloadSingle(photo)}
                            title="Download"
                            className="rounded-lg p-1.5 text-ink-muted hover:bg-zinc-100 hover:text-ink disabled:opacity-40"
                          >
                            <Download className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleReportQuick(photo.id)}
                            title="Report incorrect match"
                            className="rounded-lg p-1.5 text-ink-muted hover:bg-red-50 hover:text-red-600"
                          >
                            <Flag className="h-4 w-4" />
                          </button>
                        </div>
                      </div>

                      <div className="mt-2 flex items-center justify-between border-t border-zinc-100 pt-2 text-[11px] text-ink-subtle">
                        <span className="inline-flex items-center gap-1">
                          <Calendar className="h-3 w-3" />
                          {photo.uploaded_at
                            ? new Date(photo.uploaded_at).toLocaleDateString()
                            : '—'}
                        </span>
                        <span>
                          {photo.faces_detected} {photo.faces_detected === 1 ? 'person' : 'people'}
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {photos.length > visibleCount && (
                <div className="mt-8 flex flex-col items-center gap-2">
                  <p className="text-xs text-ink-subtle">
                    Showing {visiblePhotos.length} of {photos.length} matched photos
                  </p>
                  <button
                    type="button"
                    onClick={() => setVisibleCount((c) => c + PAGE_SIZE)}
                    className="btn-secondary"
                  >
                    Load More Photos
                  </button>
                </div>
              )}
            </>
          )}
        </>
      )}
    </ParticipantLayout>
  );
}
