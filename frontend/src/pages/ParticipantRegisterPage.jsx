import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { BrandLogo } from '../components/BrandLogo';
import { useAuth } from '../context/AuthContext';
import { api, extractTripCode } from '../lib/api';
import {
  KeyRound,
  User,
  Mail,
  Lock,
  ShieldCheck,
  ArrowRight,
  AlertCircle,
  Loader2,
  MapPin,
  CheckCircle2,
} from 'lucide-react';

export function ParticipantRegisterPage() {
  const { tripCode: routeCode } = useParams();
  const navigate = useNavigate();
  const { isAuthenticated, isParticipant, isAdmin, loginSuccess } = useAuth();
  const isParticipantSession = isAuthenticated && isParticipant;

  const [mode, setMode] = useState('register'); // 'register' | 'login'
  const [tripCode, setTripCode] = useState(() => extractTripCode(routeCode || ''));
  const [tripInfo, setTripInfo] = useState(null);
  const [lookupError, setLookupError] = useState('');
  const [lookingUp, setLookingUp] = useState(false);

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [consentGiven, setConsentGiven] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const verifyTripCode = async (codeToCheck) => {
    const clean = extractTripCode(codeToCheck);
    if (clean !== tripCode) {
      setTripCode(clean);
    }
    if (!clean) {
      setTripInfo(null);
      setLookupError('');
      return null;
    }
    setLookingUp(true);
    setLookupError('');
    try {
      const res = await api.lookupTripByCode(clean);
      setTripInfo(res.trip);
      return res.trip;
    } catch (err) {
      setTripInfo(null);
      setLookupError(err.message || 'Trip code not found');
      return null;
    } finally {
      setLookingUp(false);
    }
  };

  useEffect(() => {
    if (routeCode) {
      const extracted = extractTripCode(routeCode);
      setTripCode(extracted);
      verifyTripCode(extracted);
    }
  }, [routeCode]);

  const handleTripCodeChange = (e) => {
    const raw = e.target.value;
    if (/https?:\/\/|\/join\//i.test(raw)) {
      const extracted = extractTripCode(raw);
      setTripCode(extracted);
      if (extracted) {
        verifyTripCode(extracted);
      }
    } else {
      setTripCode(raw.toUpperCase());
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    const cleanCode = extractTripCode(tripCode);
    const codeRequired = isParticipantSession || mode === 'register';
    if (codeRequired && !cleanCode) {
      setError('Please enter your trip invite code.');
      return;
    }
    if (cleanCode && cleanCode !== tripCode) {
      setTripCode(cleanCode);
    }

    setSubmitting(true);
    try {
      if (isParticipantSession) {
        if (!consentGiven) {
          setError('Please provide explicit biometric consent to join this trip.');
          setSubmitting(false);
          return;
        }
        const res = await api.joinTripWithCode(cleanCode, true);
        navigate(`/trip/${res.trip.trip_code}/selfie`);
        return;
      }

      if (mode === 'register') {
        if (!consentGiven) {
          setError('Explicit consent is required before biometric face matching.');
          setSubmitting(false);
          return;
        }
        const res = await api.participantRegister({
          name,
          email,
          password,
          trip_code: cleanCode,
          consent_given: true,
        });
        loginSuccess(res.access_token, res.user);
        navigate(`/trip/${res.trip.trip_code}/selfie`);
      } else {
        const res = await api.participantLogin(email, password, cleanCode || null);
        loginSuccess(res.access_token, res.user);
        if (!cleanCode || res.participant?.selfie_verified) {
          navigate('/gallery');
        } else {
          navigate(`/trip/${cleanCode}/selfie`);
        }
      }
    } catch (err) {
      setError(err.message || 'Could not complete registration');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas px-4 py-10 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-lg">
        <div className="mb-8 flex items-center justify-between">
          <BrandLogo />
          <Link to="/" className="text-xs font-medium text-ink-muted hover:text-ink">
            ← Back to home
          </Link>
        </div>

        <div className="card p-5 sm:p-8">
          <h1 className="font-display text-2xl font-bold text-ink">Join Your Trip Album</h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Enter your private trip code to register and discover photos where you appear.
          </p>

          {/* Trip Code Lookup */}
          <div className="mt-6">
            <label className="label-text">Trip Access Code or Invite Link *</label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <KeyRound className="pointer-events-none absolute top-3 left-3.5 h-4 w-4 text-zinc-400" />
                <input
                  type="text"
                  value={tripCode}
                  onChange={handleTripCodeChange}
                  onBlur={() => verifyTripCode(tripCode)}
                  placeholder="e.g. TRIP-94A2 (or paste invite link)"
                  className="input-field pl-10 font-mono uppercase tracking-wider placeholder:normal-case placeholder:tracking-normal"
                />
              </div>
              <button
                type="button"
                onClick={() => verifyTripCode(tripCode)}
                disabled={lookingUp || !tripCode.trim()}
                className="btn-secondary shrink-0"
              >
                {lookingUp ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Verify'}
              </button>
            </div>

            {lookupError && (
              <p className="mt-2 text-xs font-medium text-red-600">{lookupError}</p>
            )}

            {tripInfo && (
              <div className="mt-3 rounded-xl border border-accent-border bg-accent-soft/70 p-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-accent-dark">{tripInfo.title}</p>
                    <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-accent-dark/80">
                      {tripInfo.destination && (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5" />
                          {tripInfo.destination}
                        </span>
                      )}
                      <span>{tripInfo.photo_count} album photos</span>
                    </div>
                  </div>
                  <CheckCircle2 className="h-5 w-5 shrink-0 text-accent" />
                </div>
              </div>
            )}
          </div>

          {isAdmin && (
            <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
              You are currently signed in as a Photographer. Creating or signing into a Participant account below will switch your browser session to Participant.
            </div>
          )}

          {!isParticipantSession && (
            <div className="mt-6 grid grid-cols-2 rounded-xl border border-zinc-200 bg-canvas p-1">
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError('');
                }}
                className={`rounded-lg py-2 text-xs font-semibold transition-colors ${
                  mode === 'register'
                    ? 'bg-white text-ink shadow-sm'
                    : 'text-ink-muted hover:text-ink'
                }`}
              >
                New Participant
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError('');
                }}
                className={`rounded-lg py-2 text-xs font-semibold transition-colors ${
                  mode === 'login' ? 'bg-white text-ink shadow-sm' : 'text-ink-muted hover:text-ink'
                }`}
              >
                Already Registered
              </button>
            </div>
          )}

          {error && (
            <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-3 text-sm text-red-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {!isParticipantSession && (
              <>
                {mode === 'register' && (
                  <div>
                    <label className="label-text">Your Full Name *</label>
                    <div className="relative">
                      <User className="pointer-events-none absolute top-3 left-3.5 h-4 w-4 text-zinc-400" />
                      <input
                        type="text"
                        required
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Maya Lin"
                        className="input-field pl-10"
                      />
                    </div>
                  </div>
                )}

                <div>
                  <label className="label-text">Email Address *</label>
                  <div className="relative">
                    <Mail className="pointer-events-none absolute top-3 left-3.5 h-4 w-4 text-zinc-400" />
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="maya@example.com"
                      className="input-field pl-10"
                    />
                  </div>
                </div>

                <div>
                  <label className="label-text">Password *</label>
                  <div className="relative">
                    <Lock className="pointer-events-none absolute top-3 left-3.5 h-4 w-4 text-zinc-400" />
                    <input
                      type="password"
                      required
                      minLength={6}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Minimum 6 characters"
                      className="input-field pl-10"
                    />
                  </div>
                </div>
              </>
            )}

            {(mode === 'register' || isParticipantSession) && (
              <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-zinc-200 bg-canvas p-4">
                <input
                  type="checkbox"
                  checked={consentGiven}
                  onChange={(e) => setConsentGiven(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-zinc-300 text-accent focus:ring-accent"
                />
                <span className="text-xs leading-relaxed text-ink-muted">
                  <strong className="flex items-center gap-1 font-semibold text-ink">
                    <ShieldCheck className="h-3.5 w-3.5 text-accent" />
                    Explicit Biometric Processing Consent
                  </strong>
                  I consent to TripPix extracting a mathematical facial embedding from my selfie solely to locate my photos in this trip album. Raw selfies are never stored permanently, and I can erase my facial data anytime.
                </span>
              </label>
            )}

            <button type="submit" disabled={submitting} className="btn-primary w-full py-3">
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  {mode === 'login' ? 'Signing In...' : 'Joining Trip...'}
                </>
              ) : (
                <>
                  {isParticipantSession
                    ? 'Join Trip & Verify Selfie'
                    : mode === 'login'
                    ? 'Sign In & Open Gallery'
                    : 'Continue to Selfie Verification'}
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
