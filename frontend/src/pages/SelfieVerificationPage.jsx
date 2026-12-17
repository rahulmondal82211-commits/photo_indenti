import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ParticipantLayout } from '../components/ParticipantLayout';
import { EmptyState } from '../components/EmptyState';
import { api } from '../lib/api';
import {
  Camera,
  Upload,
  ScanFace,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Images,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react';

export function SelfieVerificationPage() {
  const { tripCode } = useParams();
  const navigate = useNavigate();

  const [myTrips, setMyTrips] = useState([]);
  const [selectedTripId, setSelectedTripId] = useState('');
  const [loading, setLoading] = useState(true);

  const [mode, setMode] = useState('upload'); // 'upload' | 'camera'
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [consentGiven, setConsentGiven] = useState(true);

  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const fileInputRef = useRef(null);

  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const loadTrips = async () => {
      try {
        const res = await api.listMyTrips();
        const trips = res.trips || [];
        setMyTrips(trips);
        if (trips.length > 0) {
          const matchedTrip = tripCode
            ? trips.find((t) => t.trip_code.toUpperCase() === tripCode.toUpperCase())
            : null;
          const chosen = matchedTrip || trips[0];
          setSelectedTripId(chosen.id);
          setConsentGiven(Boolean(chosen.consent_given));
        }
      } catch (err) {
        setError(err.message || 'Failed to load your trips');
      } finally {
        setLoading(false);
      }
    };
    loadTrips();

    return () => {
      stopCamera();
    };
  }, [tripCode]);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  const startCamera = async () => {
    setCameraError('');
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 720 }, height: { ideal: 720 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraActive(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      }, 50);
    } catch {
      setCameraError('Camera access was denied or unavailable. You can upload a selfie photo instead.');
    }
  };

  const captureSnapshot = () => {
    if (!videoRef.current) return;
    const video = videoRef.current;
    if (!video.videoWidth || !video.videoHeight) {
      setCameraError('Camera is still initializing. Please wait a moment and try again.');
      return;
    }
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const captured = new File([blob], 'webcam-selfie.jpg', { type: 'image/jpeg' });
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        setFile(captured);
        setPreviewUrl(URL.createObjectURL(blob));
        setResult(null);
        setError('');
        stopCamera();
      },
      'image/jpeg',
      0.92
    );
  };

  const handleFileChange = (e) => {
    const chosen = e.target.files?.[0];
    if (!chosen) return;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(chosen);
    setPreviewUrl(URL.createObjectURL(chosen));
    setResult(null);
    setError('');
  };

  const handleSubmitSelfie = async (e) => {
    e.preventDefault();
    if (!selectedTripId) {
      setError('Select a trip first.');
      return;
    }
    if (!file) {
      setError('Please upload or capture a clear selfie showing only your face.');
      return;
    }
    if (!consentGiven) {
      setError('Explicit biometric consent is required before AI verification.');
      return;
    }

    setError('');
    setResult(null);
    setUploading(true);
    setProgress(0);
    try {
      const res = await api.uploadSelfie(selectedTripId, file, consentGiven, (pct) =>
        setProgress(pct)
      );
      setResult(res);
      setMyTrips((prev) =>
        prev.map((t) =>
          t.id === selectedTripId ? { ...t, selfie_verified: true, consent_given: true } : t
        )
      );
    } catch (err) {
      setError(err.message || 'Face verification failed. Please try a clearer front-facing selfie.');
    } finally {
      setUploading(false);
    }
  };

  const activeTrip = myTrips.find((t) => t.id === selectedTripId);

  return (
    <ParticipantLayout
      title="Selfie Verification"
      subtitle="Verify your identity once to automatically unlock all trip photos containing you."
      actions={
        <Link to="/gallery" className="btn-secondary">
          <Images className="h-4 w-4" />
          Open My Gallery
        </Link>
      }
    >
      {loading ? (
        <div className="card flex items-center justify-center py-16 text-sm text-ink-muted">
          <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
          Loading trip details...
        </div>
      ) : myTrips.length === 0 ? (
        <EmptyState
          icon={ScanFace}
          title="You haven't joined a trip yet"
          description="Join a trip using the photographer's invite code before verifying your selfie."
          action={
            <Link to="/join" className="btn-primary">
              Join a Trip
            </Link>
          }
        />
      ) : (
        <div className="grid gap-8 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <div className="card p-6 sm:p-8">
              {/* Trip selector */}
              <div className="mb-6">
                <label className="label-text">Selected Trip Album</label>
                <select
                  value={selectedTripId}
                  onChange={(e) => {
                    const id = e.target.value;
                    setSelectedTripId(id);
                    const found = myTrips.find((t) => t.id === id);
                    setConsentGiven(Boolean(found?.consent_given));
                    setResult(null);
                  }}
                  className="input-field"
                >
                  {myTrips.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title} ({t.trip_code})
                    </option>
                  ))}
                </select>
              </div>

              {/* Mode toggle */}
              <div className="mb-6 grid grid-cols-2 rounded-xl border border-zinc-200 bg-canvas p-1">
                <button
                  type="button"
                  onClick={() => {
                    stopCamera();
                    setMode('upload');
                  }}
                  className={`flex items-center justify-center gap-2 rounded-lg py-2 text-xs font-semibold transition-colors ${
                    mode === 'upload' ? 'bg-white text-ink shadow-sm' : 'text-ink-muted'
                  }`}
                >
                  <Upload className="h-3.5 w-3.5" />
                  Upload Selfie Photo
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode('camera');
                    startCamera();
                  }}
                  className={`flex items-center justify-center gap-2 rounded-lg py-2 text-xs font-semibold transition-colors ${
                    mode === 'camera' ? 'bg-white text-ink shadow-sm' : 'text-ink-muted'
                  }`}
                >
                  <Camera className="h-3.5 w-3.5" />
                  Use Live Camera
                </button>
              </div>

              {mode === 'camera' && (
                <div className="mb-6 overflow-hidden rounded-2xl border border-zinc-200 bg-zinc-950 text-center">
                  {cameraError ? (
                    <div className="p-8 text-sm text-red-300">{cameraError}</div>
                  ) : (
                    <>
                      <video
                        ref={videoRef}
                        autoPlay
                        playsInline
                        muted
                        className="mx-auto max-h-80 w-full object-cover"
                      />
                      <div className="flex justify-center gap-3 bg-zinc-900 p-3">
                        <button type="button" onClick={captureSnapshot} className="btn-primary">
                          <Camera className="h-4 w-4" />
                          Capture Selfie
                        </button>
                      </div>
                    </>
                  )}
                </div>
              )}

              {mode === 'upload' && (
                <div className="mb-6">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="flex w-full flex-col items-center justify-center rounded-2xl border-2 border-dashed border-zinc-300 bg-canvas px-6 py-10 text-center transition-colors hover:border-accent"
                  >
                    <Upload className="h-7 w-7 text-accent" />
                    <span className="mt-3 text-sm font-semibold text-ink">
                      {file ? file.name : 'Choose a clear front-facing selfie'}
                    </span>
                    <span className="mt-1 text-xs text-ink-subtle">
                      JPG, PNG, or WebP · Exactly 1 face in good lighting
                    </span>
                  </button>
                </div>
              )}

              {previewUrl && (
                <div className="mb-6 flex flex-wrap items-center gap-3 rounded-2xl border border-zinc-200 bg-canvas p-3 sm:flex-nowrap sm:gap-4">
                  <img
                    src={previewUrl}
                    alt="Selfie preview"
                    className="h-16 w-16 shrink-0 rounded-xl object-cover sm:h-20 sm:w-20"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-ink">
                      {file?.name || 'Captured Selfie'}
                    </p>
                    <p className="text-xs text-ink-subtle">
                      Ready for facial embedding extraction. Raw image will be discarded immediately after encoding.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setFile(null);
                      setPreviewUrl('');
                    }}
                    className="btn-ghost w-full shrink-0 !px-2.5 !py-1.5 text-xs sm:w-auto"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Change
                  </button>
                </div>
              )}

              <label className="mb-6 flex cursor-pointer items-start gap-3 rounded-xl border border-zinc-200 bg-canvas p-4">
                <input
                  type="checkbox"
                  checked={consentGiven}
                  onChange={(e) => setConsentGiven(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-zinc-300 text-accent focus:ring-accent"
                />
                <span className="text-xs leading-relaxed text-ink-muted">
                  <strong className="flex items-center gap-1 font-semibold text-ink">
                    <ShieldCheck className="h-3.5 w-3.5 text-accent" />
                    Biometric Processing Consent
                  </strong>
                  I confirm this is my own selfie and authorize TripPix to match its facial embedding against photos in <strong>{activeTrip?.title}</strong>.
                </span>
              </label>

              {error && (
                <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              {uploading && (
                <div className="mb-5">
                  <div className="mb-1 flex justify-between text-xs font-medium text-ink">
                    <span>Analyzing face &amp; scanning trip photos...</span>
                    <span>{progress}%</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-200">
                    <div
                      className="h-full rounded-full bg-accent transition-all duration-200"
                      style={{ width: `${progress}%` }}
                    />
                  </div>
                </div>
              )}

              <button
                type="button"
                disabled={uploading || !file}
                onClick={handleSubmitSelfie}
                className="btn-primary w-full py-3"
              >
                {uploading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Running AI Face Matching...
                  </>
                ) : (
                  <>
                    <ScanFace className="h-4 w-4" />
                    Verify Selfie &amp; Find My Photos
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Right Panel: Tips & Results */}
          <div className="space-y-6 lg:col-span-5">
            {result ? (
              <div className="card border-accent-border bg-accent-soft/40 p-6">
                <div className="flex items-center gap-2.5 text-accent-dark">
                  <CheckCircle2 className="h-6 w-6" />
                  <h2 className="font-display text-lg font-bold">Verification Complete</h2>
                </div>
                <p className="mt-2 text-sm text-ink-muted">{result.message}</p>

                <div className="mt-5 grid grid-cols-2 gap-3">
                  <div className="rounded-xl border border-zinc-200 bg-white p-4">
                    <p className="text-xs font-medium text-ink-subtle">Photos Matched</p>
                    <p className="mt-1 font-display text-2xl font-bold text-ink">
                      {result.matched_count}
                    </p>
                  </div>
                  <div className="rounded-xl border border-zinc-200 bg-white p-4">
                    <p className="text-xs font-medium text-ink-subtle">Sent to Review</p>
                    <p className="mt-1 font-display text-2xl font-bold text-ink">
                      {result.uncertain_count}
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => navigate(`/gallery?tripId=${selectedTripId}`)}
                  className="btn-primary mt-6 w-full py-3"
                >
                  <Images className="h-4 w-4" />
                  View My Personal Gallery
                </button>
              </div>
            ) : (
              <div className="card p-6">
                <h2 className="font-display text-base font-bold text-ink">
                  Tips for Accurate Matching
                </h2>
                <ul className="mt-4 space-y-3 text-sm text-ink-muted">
                  <li className="flex items-start gap-2.5">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                    Ensure your selfie contains only your face, well-lit and facing the camera.
                  </li>
                  <li className="flex items-start gap-2.5">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                    Avoid sunglasses or heavy obstructions so the model captures reliable landmarks.
                  </li>
                  <li className="flex items-start gap-2.5">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                    If the photographer uploads more photos later, new matches appear automatically.
                  </li>
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </ParticipantLayout>
  );
}
