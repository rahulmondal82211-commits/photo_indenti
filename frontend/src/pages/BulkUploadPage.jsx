import React, { useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AdminLayout } from '../components/AdminLayout';
import { EmptyState } from '../components/EmptyState';
import { api, resolveMediaUrl } from '../lib/api';
import {
  UploadCloud,
  Trash2,
  ScanFace,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Image as ImageIcon,
  FileWarning,
} from 'lucide-react';

const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_BYTES = 20 * 1024 * 1024;
const BATCH_SIZE = 15;

export function BulkUploadPage() {
  const { tripId } = useParams();
  const fileInputRef = useRef(null);

  const [trip, setTrip] = useState(null);
  const [photos, setPhotos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [dragging, setDragging] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [uploadStats, setUploadStats] = useState({
    totalFiles: 0,
    completedFiles: 0,
    currentBatchPercent: 0,
    rejectedCount: 0,
  });
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const loadData = async () => {
    try {
      const [tripRes, photosRes] = await Promise.all([
        api.getTrip(tripId),
        api.listTripPhotos(tripId),
      ]);
      setTrip(tripRes.trip);
      setPhotos(photosRes.photos || []);
    } catch (err) {
      setError(err.message || 'Failed to load trip photos');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [tripId]);

  const handleFilesSelected = async (fileList) => {
    const rawFiles = Array.from(fileList || []);
    if (rawFiles.length === 0) return;

    setError('');
    setSuccessMsg('');

    const validFiles = [];
    let rejected = 0;
    for (const file of rawFiles) {
      const typeOk = ALLOWED_TYPES.includes(file.type) || /\.(jpe?g|png|webp)$/i.test(file.name);
      if (!typeOk || file.size > MAX_BYTES || file.size === 0) {
        rejected += 1;
      } else {
        validFiles.push(file);
      }
    }

    if (validFiles.length === 0) {
      setError('No valid image files selected. Only JPG, PNG, and WebP up to 20 MB are accepted.');
      return;
    }

    setUploading(true);
    setUploadStats({
      totalFiles: validFiles.length,
      completedFiles: 0,
      currentBatchPercent: 0,
      rejectedCount: rejected,
    });

    let uploadedTotal = 0;
    try {
      for (let i = 0; i < validFiles.length; i += BATCH_SIZE) {
        const batch = validFiles.slice(i, i + BATCH_SIZE);
        const res = await api.uploadTripPhotos(tripId, batch, (pct) => {
          setUploadStats((prev) => ({
            ...prev,
            currentBatchPercent: pct,
          }));
        });
        uploadedTotal += res.uploaded_count || batch.length;
        setUploadStats((prev) => ({
          ...prev,
          completedFiles: Math.min(validFiles.length, i + batch.length),
          currentBatchPercent: 0,
        }));
        if (res.photos?.length) {
          setPhotos((prev) => [...res.photos, ...prev]);
        }
      }
      setSuccessMsg(
        `Uploaded ${uploadedTotal} photo${uploadedTotal === 1 ? '' : 's'} successfully.${
          rejected > 0 ? ` (${rejected} unsupported/oversized file(s) skipped)` : ''
        }`
      );
    } catch (err) {
      setError(err.message || 'Upload interrupted');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    handleFilesSelected(e.dataTransfer.files);
  };

  const handleDeletePhoto = async (photoId) => {
    try {
      await api.deleteTripPhoto(tripId, photoId);
      setPhotos((prev) => prev.filter((p) => p.id !== photoId));
    } catch (err) {
      setError(err.message || 'Could not delete photo');
    }
  };

  const overallPercent =
    uploadStats.totalFiles > 0
      ? Math.min(
          100,
          Math.round(
            ((uploadStats.completedFiles +
              (uploadStats.currentBatchPercent / 100) *
                Math.min(BATCH_SIZE, uploadStats.totalFiles - uploadStats.completedFiles)) /
              uploadStats.totalFiles) *
              100
          )
        )
      : 0;

  return (
    <AdminLayout
      title="Bulk Photo Upload"
      subtitle="Upload hundreds or thousands of trip photographs in batched streams."
      tripTitle={trip?.title}
      actions={
        <Link to={`/admin/trips/${tripId}/ai`} className="btn-primary">
          <ScanFace className="h-4 w-4" />
          Go to AI Processing
        </Link>
      }
    >
      {/* Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`card mb-6 border-2 border-dashed p-6 text-center transition-colors sm:p-10 ${
          dragging ? 'border-accent bg-accent-soft/50' : 'border-zinc-300 bg-white'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={(e) => handleFilesSelected(e.target.files)}
        />

        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent-soft text-accent">
          <UploadCloud className="h-7 w-7" />
        </div>
        <h2 className="mt-4 font-display text-lg font-semibold text-ink">
          Drag &amp; drop trip photos here
        </h2>
        <p className="mt-1 text-sm text-ink-muted">
          Supports JPG, PNG, and WebP up to 20 MB per photo. Select hundreds of files at once.
        </p>

        <div className="mt-6 flex justify-center">
          <button
            type="button"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
            className="btn-primary"
          >
            {uploading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Uploading Batch...
              </>
            ) : (
              'Select Photos from Computer'
            )}
          </button>
        </div>

        {/* Upload Progress Bar */}
        {uploading && (
          <div className="mx-auto mt-6 max-w-md text-left">
            <div className="mb-1.5 flex items-center justify-between text-xs font-medium text-ink">
              <span>
                Uploading {uploadStats.completedFiles} / {uploadStats.totalFiles} photos
              </span>
              <span>{overallPercent}%</span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-zinc-200">
              <div
                className="h-full rounded-full bg-accent transition-all duration-200"
                style={{ width: `${overallPercent}%` }}
              />
            </div>
            {uploadStats.rejectedCount > 0 && (
              <p className="mt-2 flex items-center gap-1 text-xs text-amber-700">
                <FileWarning className="h-3.5 w-3.5" />
                {uploadStats.rejectedCount} invalid or oversized files skipped
              </p>
            )}
          </div>
        )}
      </div>

      {error && (
        <div className="mb-5 flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div className="mb-5 flex items-center justify-between gap-3 rounded-xl border border-accent-border bg-accent-soft px-4 py-3 text-sm text-accent-dark">
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
          <Link to={`/admin/trips/${tripId}/ai`} className="font-semibold underline">
            Run Face Detection →
          </Link>
        </div>
      )}

      {/* Uploaded Photos Grid */}
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-ink">
          Uploaded Album Photos ({photos.length})
        </h3>
      </div>

      {loading ? (
        <div className="card flex items-center justify-center py-14 text-sm text-ink-muted">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-accent" />
          Loading album photos...
        </div>
      ) : photos.length === 0 ? (
        <EmptyState
          icon={ImageIcon}
          title="No photos uploaded yet"
          description="Drop your trip photography above to start building this album."
        />
      ) : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5">
          {photos.map((photo) => (
            <div key={photo.id} className="card group overflow-hidden">
              <div className="relative aspect-[4/3] bg-zinc-100">
                <img
                  src={resolveMediaUrl(photo.signed_url)}
                  alt={photo.original_filename}
                  loading="lazy"
                  className="h-full w-full object-cover"
                />
                <button
                  type="button"
                  onClick={() => handleDeletePhoto(photo.id)}
                  title="Delete photo"
                  className="absolute top-2 right-2 rounded-lg bg-white/95 p-1.5 text-red-600 opacity-100 shadow-sm transition-opacity hover:bg-white sm:opacity-0 sm:group-hover:opacity-100"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
                <div className="absolute bottom-2 left-2 rounded-md bg-black/65 px-2 py-0.5 text-[11px] font-medium text-white backdrop-blur-sm">
                  {photo.ai_processed
                    ? `${photo.faces_detected} face${photo.faces_detected === 1 ? '' : 's'}`
                    : 'Pending AI'}
                </div>
              </div>
              <div className="px-3 py-2">
                <p className="truncate text-xs font-medium text-ink" title={photo.original_filename}>
                  {photo.original_filename}
                </p>
                <p className="text-[11px] text-ink-subtle">
                  {photo.width && photo.height ? `${photo.width}×${photo.height}` : 'Image'} ·{' '}
                  {(photo.size_bytes / (1024 * 1024)).toFixed(1)} MB
                </p>
              </div>
            </div>
          ))}
        </div>
      )}
    </AdminLayout>
  );
}
