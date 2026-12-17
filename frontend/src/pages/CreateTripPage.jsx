import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AdminLayout } from '../components/AdminLayout';
import { api } from '../lib/api';
import { ArrowRight, AlertCircle, Loader2, Sliders } from 'lucide-react';

export function CreateTripPage() {
  const [title, setTitle] = useState('');
  const [destination, setDestination] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [description, setDescription] = useState('');
  const [matchThreshold, setMatchThreshold] = useState(0.38);
  const [uncertainThreshold, setUncertainThreshold] = useState(0.28);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (Number(uncertainThreshold) >= Number(matchThreshold)) {
      setError('Uncertain threshold must be lower than the auto-match threshold.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.createTrip({
        title,
        destination,
        start_date: startDate,
        end_date: endDate,
        description,
        match_threshold: Number(matchThreshold),
        uncertain_threshold: Number(uncertainThreshold),
      });
      navigate(`/admin/trips/${res.trip.id}/upload`);
    } catch (err) {
      setError(err.message || 'Failed to create trip');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AdminLayout
      title="Create New Trip"
      subtitle="Set up a private trip album and generate a unique participant access code."
      actions={
        <Link to="/admin" className="btn-secondary">
          Cancel
        </Link>
      }
    >
      <div className="card max-w-2xl p-6 sm:p-8">
        {error && (
          <div className="mb-6 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label className="label-text">Trip Album Name *</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Amalfi Coast Summer Tour 2026"
              className="input-field"
            />
          </div>

          <div>
            <label className="label-text">Destination</label>
            <input
              type="text"
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              placeholder="e.g. Positano & Capri, Italy"
              className="input-field"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Start Date</label>
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">End Date</label>
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="input-field"
              />
            </div>
          </div>

          <div>
            <label className="label-text">Trip Description</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Brief note shown to participants when they join this album..."
              className="input-field resize-none"
            />
          </div>

          {/* Configurable AI Similarity Thresholds */}
          <div className="rounded-2xl border border-zinc-200 bg-canvas p-5">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-ink">
              <Sliders className="h-4 w-4 text-accent" />
              AI Face Matching Sensitivity
            </div>
            <p className="mb-4 text-xs text-ink-muted">
              Higher match thresholds reduce false positives; scores between the uncertain and match thresholds go to your manual review queue.
            </p>

            <div className="grid gap-5 sm:grid-cols-2">
              <div>
                <div className="mb-1 flex justify-between text-xs font-medium text-ink">
                  <span>Auto-Match Threshold</span>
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
          </div>

          <div className="flex items-center justify-end gap-3 pt-2">
            <Link to="/admin" className="btn-secondary">
              Cancel
            </Link>
            <button type="submit" disabled={submitting} className="btn-primary px-6">
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Creating Trip...
                </>
              ) : (
                <>
                  Create Trip &amp; Upload Photos
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </AdminLayout>
  );
}
