import React, { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { AdminLayout } from '../components/AdminLayout';
import { EmptyState } from '../components/EmptyState';
import { api } from '../lib/api';
import {
  Users,
  CheckCircle2,
  Clock,
  Trash2,
  Copy,
  Check,
  AlertCircle,
  Loader2,
  ShieldCheck,
} from 'lucide-react';

export function TripParticipantsPage() {
  const { tripId } = useParams();
  const [trip, setTrip] = useState(null);
  const [participants, setParticipants] = useState([]);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);
  const [busyId, setBusyId] = useState('');
  const [error, setError] = useState('');

  const loadData = async () => {
    setError('');
    try {
      const [tripRes, partRes] = await Promise.all([
        api.getTrip(tripId),
        api.listTripParticipants(tripId),
      ]);
      setTrip(tripRes.trip);
      setParticipants(partRes.participants || []);
    } catch (err) {
      setError(err.message || 'Failed to load participants');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [tripId]);

  const copyInviteLink = async () => {
    if (!trip) return;
    await navigator.clipboard.writeText(`${window.location.origin}/join/${trip.trip_code}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleRemoveParticipant = async (participant) => {
    if (
      !window.confirm(
        `Remove ${participant.name} from this trip and permanently delete their facial embedding & matches?`
      )
    ) {
      return;
    }
    setBusyId(participant.id);
    try {
      await api.deleteTripParticipant(tripId, participant.id);
      setParticipants((prev) => prev.filter((p) => p.id !== participant.id));
    } catch (err) {
      setError(err.message || 'Failed to remove participant');
    } finally {
      setBusyId('');
    }
  };

  return (
    <AdminLayout
      title="Trip Participants"
      subtitle="View registered travelers, biometric consent records, and matched photo counts."
      tripTitle={trip?.title}
      actions={
        trip && (
          <button type="button" onClick={copyInviteLink} className="btn-secondary">
            {copied ? <Check className="h-4 w-4 text-accent" /> : <Copy className="h-4 w-4" />}
            {copied ? 'Invite Link Copied' : `Invite Code: ${trip.trip_code}`}
          </button>
        )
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
          Loading participants...
        </div>
      ) : participants.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No participants have joined yet"
          description="Share your private trip invite link or trip code so travelers can register with a selfie."
          action={
            trip && (
              <button type="button" onClick={copyInviteLink} className="btn-primary">
                <Copy className="h-4 w-4" />
                Copy Trip Invite Link ({trip.trip_code})
              </button>
            )
          }
        />
      ) : (
        <>
          {/* Mobile / Small Tablet Cards */}
          <div className="space-y-3 md:hidden">
            {participants.map((p) => (
              <div key={p.id} className="card p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-ink">{p.name}</p>
                    <p className="truncate text-xs text-ink-subtle">{p.email}</p>
                  </div>
                  <button
                    type="button"
                    disabled={busyId === p.id}
                    onClick={() => handleRemoveParticipant(p)}
                    className="btn-ghost shrink-0 !px-2.5 !py-1.5 text-xs text-red-600 hover:bg-red-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Remove
                  </button>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-zinc-100 pt-3 text-xs">
                  {p.consent_given ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-accent-soft px-2.5 py-0.5 font-medium text-accent-dark">
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Consent Granted
                    </span>
                  ) : (
                    <span className="rounded-full bg-zinc-100 px-2.5 py-0.5 text-ink-subtle">
                      Consent Pending
                    </span>
                  )}

                  {p.selfie_verified ? (
                    <span className="inline-flex items-center gap-1 font-medium text-accent-dark">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Selfie Verified
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-amber-700">
                      <Clock className="h-3.5 w-3.5" />
                      Awaiting Selfie
                    </span>
                  )}
                </div>

                <div className="mt-2.5 flex items-center justify-between text-xs text-ink-muted">
                  <span className="font-medium text-ink">
                    {p.matched_count} matched
                    {p.uncertain_count > 0 && ` (${p.uncertain_count} uncertain)`}
                  </span>
                  <span className="text-ink-subtle">
                    Joined {p.joined_at ? new Date(p.joined_at).toLocaleDateString() : '—'}
                  </span>
                </div>
              </div>
            ))}
          </div>

          {/* Desktop Table */}
          <div className="card hidden overflow-hidden md:block">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-zinc-200 bg-canvas text-xs font-semibold uppercase tracking-wider text-ink-subtle">
                  <tr>
                    <th className="px-6 py-3.5">Participant</th>
                    <th className="px-6 py-3.5">Consent</th>
                    <th className="px-6 py-3.5">Selfie Status</th>
                    <th className="px-6 py-3.5">Matched Photos</th>
                    <th className="px-6 py-3.5">Joined</th>
                    <th className="px-6 py-3.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {participants.map((p) => (
                    <tr key={p.id} className="hover:bg-zinc-50/70">
                      <td className="px-6 py-4">
                        <p className="font-semibold text-ink">{p.name}</p>
                        <p className="text-xs text-ink-subtle">{p.email}</p>
                      </td>
                      <td className="px-6 py-4">
                        {p.consent_given ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-accent-dark">
                            <ShieldCheck className="h-3.5 w-3.5" />
                            Granted
                          </span>
                        ) : (
                          <span className="text-xs text-ink-subtle">Pending</span>
                        )}
                      </td>
                      <td className="px-6 py-4">
                        {p.selfie_verified ? (
                          <span className="inline-flex items-center gap-1 text-xs font-medium text-accent-dark">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Verified
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-amber-700">
                            <Clock className="h-3.5 w-3.5" />
                            Awaiting Selfie
                          </span>
                        )}
                      </td>
                      <td className="px-6 py-4 font-medium text-ink">
                        {p.matched_count} matched
                        {p.uncertain_count > 0 && (
                          <span className="ml-1.5 text-xs text-amber-700">
                            ({p.uncertain_count} uncertain)
                          </span>
                        )}
                      </td>
                      <td className="px-6 py-4 text-xs text-ink-subtle">
                        {p.joined_at ? new Date(p.joined_at).toLocaleDateString() : '—'}
                      </td>
                      <td className="px-6 py-4 text-right">
                        <button
                          type="button"
                          disabled={busyId === p.id}
                          onClick={() => handleRemoveParticipant(p)}
                          className="btn-ghost !px-3 !py-1.5 text-xs text-red-600 hover:bg-red-50 hover:text-red-700"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </AdminLayout>
  );
}
