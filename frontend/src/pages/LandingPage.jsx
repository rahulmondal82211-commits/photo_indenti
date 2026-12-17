import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { extractTripCode } from '../lib/api';
import { Navbar } from '../components/Navbar';
import { Footer } from '../components/Footer';
import {
  ArrowRight,
  Camera,
  ScanFace,
  Sparkles,
  Lock,
  Download,
  Users,
  ShieldCheck,
  CheckCircle2,
  Trash2,
  Image as ImageIcon,
} from 'lucide-react';

const TRAVEL_PHOTOS = [
  {
    src: 'https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=900&q=80',
    alt: 'Friends walking along a golden shoreline at sunset',
    caption: 'Amalfi Coast · Day 02',
    span: 'md:col-span-2 md:row-span-2',
  },
  {
    src: 'https://images.unsplash.com/photo-1527631746610-bca00a040d60?auto=format&fit=crop&w=700&q=80',
    alt: 'Travelers exploring historic cliffside streets',
    caption: 'Santorini Walk · 42 photos matched',
    span: '',
  },
  {
    src: 'https://images.unsplash.com/photo-1469854523086-cc02fe5d8800?auto=format&fit=crop&w=700&q=80',
    alt: 'Road trip canyon overlook at dawn',
    caption: 'Desert Highway · Group album',
    span: '',
  },
  {
    src: 'https://images.unsplash.com/photo-1501555088652-021faa106b9b?auto=format&fit=crop&w=700&q=80',
    alt: 'Alpine ridge hike with panoramic valley views',
    caption: 'Dolomites Ridge · 18 people tagged',
    span: '',
  },
  {
    src: 'https://images.unsplash.com/photo-1539635278303-d4002c07eae3?auto=format&fit=crop&w=700&q=80',
    alt: 'Group of friends laughing together on vacation',
    caption: 'Evening Terrace · Instant gallery',
    span: '',
  },
];

export function LandingPage() {
  const [tripCode, setTripCode] = useState('');
  const navigate = useNavigate();

  const handleQuickJoin = (e) => {
    e.preventDefault();
    const cleaned = extractTripCode(tripCode);
    if (cleaned) {
      navigate(`/join/${encodeURIComponent(cleaned)}`);
    } else {
      navigate('/join');
    }
  };

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <Navbar />

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-zinc-200/70 bg-white">
        <div className="mx-auto max-w-7xl px-4 pt-16 pb-20 sm:px-6 lg:px-8 lg:pt-24 lg:pb-28">
          <div className="grid items-center gap-12 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-canvas px-3.5 py-1.5 text-xs font-medium text-ink-muted">
                <Sparkles className="h-3.5 w-3.5 text-accent" />
                AI-Powered Private Trip Galleries
              </div>

              <h1 className="mt-6 font-display text-3xl font-bold tracking-tight text-ink sm:text-5xl lg:text-[54px] lg:leading-[1.08]">
                Every Memory. Right Where You Belong.
              </h1>

              <p className="mt-5 max-w-xl text-base leading-relaxed text-ink-muted sm:text-lg">
                Thousands of trip photos, one personal gallery. Find your memories with AI.
              </p>

              {/* Quick Join + Primary CTAs */}
              <form
                onSubmit={handleQuickJoin}
                className="mt-8 flex max-w-lg flex-col gap-2.5 sm:flex-row"
              >
                <input
                  type="text"
                  value={tripCode}
                  onChange={(e) => setTripCode(e.target.value)}
                  placeholder="Enter trip code (e.g. TRIP-2026)"
                  aria-label="Trip code"
                  className="input-field h-12 flex-1 uppercase tracking-wide placeholder:normal-case placeholder:tracking-normal"
                />
                <button type="submit" className="btn-primary h-12 shrink-0 px-6">
                  Join a Trip
                  <ArrowRight className="h-4 w-4" />
                </button>
              </form>

              <div className="mt-4 flex flex-wrap items-center gap-4">
                <Link to="/admin/login" className="btn-secondary h-11">
                  <Camera className="h-4 w-4 text-ink-muted" />
                  Photographer / Admin Login
                </Link>
                <span className="text-xs text-ink-subtle">
                  Private biometric matching · Consent-first
                </span>
              </div>
            </div>

            {/* Hero Editorial Visual */}
            <div className="lg:col-span-6">
              <div className="relative rounded-3xl border border-zinc-200 bg-canvas p-3 shadow-elevated">
                <div className="grid grid-cols-2 gap-3">
                  <div className="col-span-2 overflow-hidden rounded-2xl bg-zinc-100">
                    <img
                      src={TRAVEL_PHOTOS[0].src}
                      alt={TRAVEL_PHOTOS[0].alt}
                      className="h-64 w-full object-cover transition-transform duration-500 hover:scale-[1.02] sm:h-72"
                    />
                  </div>
                  <div className="overflow-hidden rounded-2xl bg-zinc-100">
                    <img
                      src={TRAVEL_PHOTOS[1].src}
                      alt={TRAVEL_PHOTOS[1].alt}
                      className="h-40 w-full object-cover transition-transform duration-500 hover:scale-[1.02]"
                    />
                  </div>
                  <div className="overflow-hidden rounded-2xl bg-zinc-100">
                    <img
                      src={TRAVEL_PHOTOS[4].src}
                      alt={TRAVEL_PHOTOS[4].alt}
                      className="h-40 w-full object-cover transition-transform duration-500 hover:scale-[1.02]"
                    />
                  </div>
                </div>

                {/* Floating AI Match Card */}
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-zinc-200/90 bg-white px-4 py-3">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-soft text-accent">
                      <ScanFace className="h-5 w-5" />
                    </div>
                    <div>
                      <p className="text-xs font-semibold text-ink">Personal Gallery Ready</p>
                      <p className="text-[11px] text-ink-subtle">
                        Facial embeddings matched across 1,420 trip photos
                      </p>
                    </div>
                  </div>
                  <span className="rounded-full bg-accent-soft px-2.5 py-1 text-xs font-semibold text-accent-dark">
                    Verified
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-widest text-accent">
            How It Works
          </p>
          <h2 className="mt-2 font-display text-3xl font-bold text-ink">
            From thousands of shared frames to your own curated album
          </h2>
          <p className="mt-3 text-base text-ink-muted">
            Built for photographers leading group expeditions and participants who want their photos without scrolling through thousands of strangers' shots.
          </p>
        </div>

        <div className="mt-12 grid gap-6 md:grid-cols-3">
          {[
            {
              step: '01',
              icon: Camera,
              title: 'Photographer Uploads in Bulk',
              desc: 'Create a private trip album, share an invite code, and upload hundreds or thousands of trip photos in one drag-and-drop batch.',
            },
            {
              step: '02',
              icon: ScanFace,
              title: 'Participants Verify with a Selfie',
              desc: 'Join with your trip code, give explicit biometric consent, and take or upload one clear selfie. Raw selfies are discarded immediately after encoding.',
            },
            {
              step: '03',
              icon: Download,
              title: 'Discover & Download Instantly',
              desc: 'AI matches your facial embedding across every group photo and builds your private gallery with single downloads or a one-click ZIP archive.',
            },
          ].map((item) => (
            <div key={item.step} className="card p-7 transition-shadow duration-200 hover:shadow-elevated">
              <div className="flex items-center justify-between">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent-soft text-accent">
                  <item.icon className="h-5 w-5" />
                </div>
                <span className="font-display text-xs font-bold tracking-widest text-ink-subtle">
                  STEP {item.step}
                </span>
              </div>
              <h3 className="mt-5 text-lg font-semibold text-ink">{item.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">{item.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Feature Cards */}
      <section id="features" className="border-y border-zinc-200/80 bg-white py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div className="max-w-xl">
              <p className="text-xs font-semibold uppercase tracking-widest text-accent">
                Platform Capabilities
              </p>
              <h2 className="mt-2 font-display text-3xl font-bold text-ink">
                Precision face recognition with strict privacy guardrails
              </h2>
            </div>
            <Link to="/join" className="btn-secondary shrink-0">
              Try Joining a Trip
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {[
              {
                icon: Users,
                title: 'Multi-Person Group Detection',
                desc: 'Detects and indexes every face in crowded group shots so nobody gets left out of a shared memory.',
              },
              {
                icon: CheckCircle2,
                title: 'Uncertain Match Review Queue',
                desc: 'Configurable similarity thresholds route borderline matches to the photographer for quick human approval or rejection.',
              },
              {
                icon: Lock,
                title: 'Private Signed Downloads',
                desc: 'Photos live in private storage. Participants only receive time-limited signed URLs for photos verified to contain them.',
              },
              {
                icon: ShieldCheck,
                title: 'Explicit Biometric Consent',
                desc: 'Every participant reviews and confirms consent before facial embeddings are ever generated or compared.',
              },
              {
                icon: Trash2,
                title: 'One-Click Face Data Deletion',
                desc: 'Participants can erase their facial embedding or full account at any moment directly from their gallery or download center.',
              },
              {
                icon: ImageIcon,
                title: 'False Match Reporting',
                desc: 'Spot an incorrect tag? Report it in one click from the photo preview to immediately remove it and notify the admin.',
              },
            ].map((feat) => (
              <div key={feat.title} className="rounded-2xl border border-zinc-200/80 bg-canvas p-6">
                <feat.icon className="h-5 w-5 text-accent" />
                <h3 className="mt-4 text-base font-semibold text-ink">{feat.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">{feat.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Travel Photography Showcase */}
      <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
        <div className="mb-10 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-accent">
              Curated Stories
            </p>
            <h2 className="mt-2 font-display text-3xl font-bold text-ink">
              Built for college tours, retreats, and expeditions
            </h2>
          </div>
          <p className="max-w-sm text-sm text-ink-muted">
            Every trip gets its own isolated album, access code, and participant roster.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-4 md:grid-rows-2">
          {TRAVEL_PHOTOS.map((photo, idx) => (
            <div
              key={idx}
              className={`group relative overflow-hidden rounded-2xl border border-zinc-200 bg-zinc-100 ${photo.span}`}
            >
              <img
                src={photo.src}
                alt={photo.alt}
                className="h-full min-h-[210px] w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
              />
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/65 via-black/20 to-transparent p-4">
                <p className="text-xs font-medium text-white">{photo.caption}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Privacy & CTA Banner */}
      <section id="privacy" className="mx-auto max-w-7xl px-4 pb-20 sm:px-6 lg:px-8">
        <div className="card flex flex-col items-start justify-between gap-8 p-8 sm:p-12 lg:flex-row lg:items-center">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-accent">
              <ShieldCheck className="h-4 w-4" />
              Privacy by Architecture
            </div>
            <h2 className="mt-2 font-display text-2xl font-bold text-ink sm:text-3xl">
              Ready to find your trip photos in seconds?
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-ink-muted">
              Facial embeddings are never exposed to the browser, selfies are never stored as raw files, and you stay in full control of your biometric data.
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link to="/join" className="btn-primary px-6 py-3">
              Join a Trip
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link to="/admin/login" className="btn-secondary px-6 py-3">
              Photographer Login
            </Link>
          </div>
        </div>
      </section>

      <Footer />
    </div>
  );
}
