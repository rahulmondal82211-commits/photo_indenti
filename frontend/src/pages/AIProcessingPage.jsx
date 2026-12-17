import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AdminLayout } from '../components/AdminLayout';
import { EmptyState } from '../components/EmptyState';
import { api, resolveMediaUrl } from '../lib/api';
import {
  ScanFace,
  Play,
  Check,
  X,
  AlertCircle,
  Loader2,
  CheckCircle2,
  Flag,
  UploadCloud,
} from 'lucide-react';

export function AIProcessingPage() {
  const { tripId } = useParams();
  const [trip, setTrip] = useState(null);
  const [statusData, setStatusData] = useState(null);
  const [reviews, setReviews] = useState([]);
  const [filterStatus, setFilterStatus] = useState('pending'); // 'pending' | 'uncertain' | 'reported' | 'all'
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [busyMatchId, setBusyMatchId] = useState('');
  const [error, setError] = useState('');

  const [matchThreshold, setMatchThreshold] = useState(0.38);
  const [uncertainThreshold, setUncertainThreshold] = useState(0.28);

  const loadAll = async (silent = false) => {
    if (!silent) setError('');
    try {
      const [tripRes, aiRes, revRes] = await Promise.all([
        api.getTrip(tripId),
        api.getAIStatus(tripId),
        api.listAIReviewQueue(tripId, filterStatus === 'all' ? '' : filterStatus),
      ]);
      setTrip(tripRes.trip);
      setStatusData(aiRes);
      setReviews(revRes.reviews || []);
      if (!silent) {
        setMatchThreshold(tripRes.trip.match_threshold ?? 0.38);
        setUncertainThreshold(tripRes.trip.uncertain_threshold ?? 0.28);
      }
    } catch (err) {
      setError(err.message || 'Failed to load AI status');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [tripId, filterStatus]);

  useEffect(() => {
    if (statusData?.ai_status !== 'processing') return undefined;
    const timer = setInterval(() => {
      loadAll(true);
    }, 1500);
    return () => clearInterval(timer);
  }, [statusData?.ai_status, tripId, filterStatus]);

  const handleStartProcessing = async () => {
    setError('');
    if (Number(uncertainThreshold) >= Number(matchThreshold)) {
      setError('Uncertain threshold must be less than Auto-Match threshold.');
      return;
    }
    setStarting(true);
    try {
      const res = await api.startAIProcessing(tripId, {
        match_threshold: Number(matchThreshold),
        uncertain_threshold: Number(uncertainThreshold),
        reprocess_all: true,
      });
      setStatusData(res);
      setTimeout(() => loadAll(true), 600);
    } catch (err) {
      setError(err.message || 'Could not start AI processing');
    } finally {
      setStarting(false);
    }
  };

  const handleReviewDecision = async (matchId, decision) => {
    setBusyMatchId(matchId);
    setError('');
    try {
      await api.reviewMatch(tripId, matchId, decision);
      await loadAll(true);
    } catch (err) {
      setError(err.message || 'Failed to update match');
    } finally {
      setBusyMatchId('');
    }
  };

  return (
    <AdminLayout
      title="AI Processing & Review"
      subtitle="Extract facial embeddings, match verified participants, and review uncertain matches."
      tripTitle={trip?.title}
      actions={
        <Link to={`/admin/trips/${tripId}/upload`} className="btn-secondary">
          <UploadCloud className="h-4 w-4" />
          Upload More Photos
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
        <div className="card flex items-center justify-center py-16 text-sm text-ink-muted">
          <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
          Loading AI pipeline status...
        </div>
      ) : (
        <>
          {/* Pipeline Controls & Status */}
          <div className="card mb-8 p-6">
            <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
              <div className="flex-1">
                <div className="flex items-center gap-2.5">
                  <ScanFace className="h-5 w-5 text-accent" />
                  <h2 className="font-display text-lg font-bold text-ink">
                    OpenCV YuNet + SFace Pipeline
                  </h2>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      statusData?.ai_status === 'completed'
                        ? 'bg-accent-soft text-accent-dark'
                        : statusData?.ai_status === 'processing'
                        ? 'bg-amber-50 text-amber-700'
                        : statusData?.ai_status === 'failed'
                        ? 'bg-red-50 text-red-700'
                        : 'bg-zinc-100 text-ink-muted'
                    }`}
                  >
                    {statusData?.ai_status || 'idle'}
                  </span>
                </div>
                <p className="mt-1.5 text-sm text-ink-muted">
                  {statusData?.ai_message ||
                    'Run face detection across all uploaded album photos and compare against participant selfie embeddings.'}
                </p>

                {statusData?.ai_status === 'processing' && (
                  <div className="mt-4 max-w-lg">
                    <div className="mb-1 flex justify-between text-xs font-medium text-ink">
                      <span>Processing photos...</span>
                      <span>{statusData?.ai_progress || 0}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-200">
                      <div
                        className="h-full rounded-full bg-accent transition-all duration-300"
                        style={{ width: `${statusData?.ai_progress || 0}%` }}
                      />
                    </div>
                  </div>
                )}
              </div>

              <button
                type="button"
                disabled={starting || statusData?.ai_status === 'processing'}
                onClick={handleStartProcessing}
                className="btn-primary shrink-0 px-6 py-3"
              >
                {starting || statusData?.ai_status === 'processing' ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4" />
                    Run Face Detection &amp; Matching
                  </>
                )}
              </button>
            </div>

            {/* Threshold Sliders */}
            <div className="mt-6 grid gap-6 border-t border-zinc-100 pt-5 sm:grid-cols-2">
              <div>
                <div className="mb-1 flex justify-between text-xs font-medium text-ink">
                  <span>Auto-Match Cosine Threshold</span>
                  <span className="font-mono text-accent">{Number(matchThreshold).toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min="0.28"
                  max="0.60"
                  step="0.01"
                  value={matchThreshold}
                  onChange={(e) => setMatchThreshold(e.target.value)}
                  className="w-full accent-[#0F766E]"
                />
              </div>
              <div>
                <div className="mb-1 flex justify-between text-xs font-medium text-ink">
                  <span>Uncertain Review Threshold</span>
                  <span className="font-mono text-ink-muted">
                    {Number(uncertainThreshold).toFixed(2)}
                  </span>
                </div>
                <input
                  type="range"
                  min="0.18"
                  max="0.45"
                  step="0.01"
                  value={uncertainThreshold}
                  onChange={(e) => setUncertainThreshold(e.target.value)}
                  className="w-full accent-[#0F766E]"
                />
              </div>
            </div>

            {/* Metrics */}
            <div className="mt-6 grid grid-cols-2 gap-3 border-t border-zinc-100 pt-5 sm:grid-cols-3 lg:grid-cols-5">
              {[
                { label: 'Total Photos', value: statusData?.total_photos ?? 0 },
                { label: 'Processed', value: statusData?.processed_photos ?? 0 },
                { label: 'Faces Indexed', value: statusData?.faces_detected ?? 0 },
                { label: 'Auto-Matched', value: statusData?.matched_count ?? 0 },
                {
                  label: 'Needs Review',
                  value: (statusData?.uncertain_count ?? 0) + (statusData?.reported_count ?? 0),
                },
              ].map((m) => (
                <div key={m.label} className="rounded-xl border border-zinc-200/70 bg-canvas p-3.5">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-ink-subtle">
                    {m.label}
                  </p>
                  <p className="mt-1 font-display text-xl font-bold text-ink">{m.value}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Manual Review Queue */}
          <div className="mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h2 className="font-display text-lg font-bold text-ink">Manual Review Queue</h2>
              <p className="text-xs text-ink-muted">
                Review borderline confidence matches or photos flagged by participants as incorrect.
              </p>
            </div>
            <div className="inline-flex max-w-full overflow-x-auto rounded-xl border border-zinc-200 bg-white p-1">
              {[
                { id: 'pending', label: 'Needs Review' },
                { id: 'uncertain', label: 'Uncertain' },
                { id: 'reported', label: 'Reported' },
                { id: 'all', label: 'All Matches' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilterStatus(tab.id)}
                  className={`shrink-0 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                    filterStatus === tab.id
                      ? 'bg-accent-soft text-accent-dark'
                      : 'text-ink-muted hover:text-ink'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {reviews.length === 0 ? (
            <EmptyState
              icon={CheckCircle2}
              title="Review queue is clear"
              description="No uncertain or reported face matches require manual review right now."
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {reviews.map((item) => {
                const bbox = item.bbox || [0, 0, 0, 0];
                return (
                  <div key={item.match_id} className="card overflow-hidden">
                    <div className="relative flex aspect-[4/3] items-center justify-center bg-zinc-950/90 p-2">
                      <div className="relative inline-flex max-h-full max-w-full overflow-hidden rounded-lg">
                        <img
                          src={resolveMediaUrl(item.photo_url)}
                          alt={item.original_filename}
                          className="block max-h-[240px] w-auto max-w-full object-contain"
                        />
                        {bbox[2] > 0 && bbox[3] > 0 && (
                          <div
                            className="pointer-events-none absolute rounded-md border-2 border-amber-400 shadow-[0_0_0_9999px_rgba(0,0,0,0.28)]"
                            style={{
                              left: `${bbox[0] * 100}%`,
                              top: `${bbox[1] * 100}%`,
                              width: `${bbox[2] * 100}%`,
                              height: `${bbox[3] * 100}%`,
                            }}
                          />
                        )}
                      </div>
                      <span
                        className={`absolute top-2.5 left-2.5 inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          item.status === 'reported'
                            ? 'bg-red-600 text-white'
                            : item.status === 'uncertain'
                            ? 'bg-amber-500 text-white'
                            : item.status === 'matched'
                            ? 'bg-accent text-white'
                            : 'bg-zinc-700 text-white'
                        }`}
                      >
                        {item.status === 'reported' && <Flag className="h-3 w-3" />}
                        {item.status}
                      </span>
                    </div>

                    <div className="p-4">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-ink">
                            {item.participant_name}
                          </p>
                          <p className="truncate text-xs text-ink-subtle">
                            {item.participant_email}
                          </p>
                        </div>
                        <span className="shrink-0 rounded-lg border border-zinc-200 bg-canvas px-2 py-1 font-mono text-xs font-semibold text-ink">
                          {(item.similarity * 100).toFixed(0)}% sim
                        </span>
                      </div>

                      {item.report_reason && (
                        <p className="mt-2 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs text-red-700">
                          Report: {item.report_reason}
                        </p>
                      )}

                      <div className="mt-4 grid grid-cols-2 gap-2">
                        <button
                          type="button"
                          disabled={busyMatchId === item.match_id}
                          onClick={() => handleReviewDecision(item.match_id, 'approve')}
                          className="btn-primary !py-2 text-xs"
                        >
                          <Check className="h-3.5 w-3.5" />
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={busyMatchId === item.match_id}
                          onClick={() => handleReviewDecision(item.match_id, 'reject')}
                          className="btn-danger !py-2 text-xs"
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}
    </AdminLayout>
  );
}
