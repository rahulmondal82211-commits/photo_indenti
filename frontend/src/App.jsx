import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './components/ProtectedRoute';

import { LandingPage } from './pages/LandingPage';
import { AdminLoginPage } from './pages/AdminLoginPage';
import { AdminDashboardPage } from './pages/AdminDashboardPage';
import { CreateTripPage } from './pages/CreateTripPage';
import { BulkUploadPage } from './pages/BulkUploadPage';
import { AIProcessingPage } from './pages/AIProcessingPage';
import { TripParticipantsPage } from './pages/TripParticipantsPage';
import { ParticipantRegisterPage } from './pages/ParticipantRegisterPage';
import { SelfieVerificationPage } from './pages/SelfieVerificationPage';
import { PersonalGalleryPage } from './pages/PersonalGalleryPage';
import { PhotoPreviewPage } from './pages/PhotoPreviewPage';
import { DownloadCenterPage } from './pages/DownloadCenterPage';

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* 1. Landing Page */}
          <Route path="/" element={<LandingPage />} />

          {/* 2. Admin Login */}
          <Route path="/admin/login" element={<AdminLoginPage />} />

          {/* 3. Admin Dashboard */}
          <Route
            path="/admin"
            element={
              <ProtectedRoute role="admin">
                <AdminDashboardPage />
              </ProtectedRoute>
            }
          />

          {/* 4. Create New Trip */}
          <Route
            path="/admin/trips/new"
            element={
              <ProtectedRoute role="admin">
                <CreateTripPage />
              </ProtectedRoute>
            }
          />

          {/* 5. Bulk Photo Upload */}
          <Route
            path="/admin/trips/:tripId/upload"
            element={
              <ProtectedRoute role="admin">
                <BulkUploadPage />
              </ProtectedRoute>
            }
          />

          {/* 6. AI Processing Dashboard */}
          <Route
            path="/admin/trips/:tripId/ai"
            element={
              <ProtectedRoute role="admin">
                <AIProcessingPage />
              </ProtectedRoute>
            }
          />

          {/* 7. Trip Participants */}
          <Route
            path="/admin/trips/:tripId/participants"
            element={
              <ProtectedRoute role="admin">
                <TripParticipantsPage />
              </ProtectedRoute>
            }
          />

          {/* 8. Participant Registration */}
          <Route path="/join" element={<ParticipantRegisterPage />} />
          <Route path="/join/:tripCode" element={<ParticipantRegisterPage />} />

          {/* 9. Selfie Verification */}
          <Route
            path="/selfie"
            element={
              <ProtectedRoute role="participant">
                <SelfieVerificationPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/trip/:tripCode/selfie"
            element={
              <ProtectedRoute role="participant">
                <SelfieVerificationPage />
              </ProtectedRoute>
            }
          />

          {/* 10. My Personal Gallery */}
          <Route
            path="/gallery"
            element={
              <ProtectedRoute role="participant">
                <PersonalGalleryPage />
              </ProtectedRoute>
            }
          />

          {/* 11. Photo Preview */}
          <Route
            path="/gallery/photo/:photoId"
            element={
              <ProtectedRoute role="participant">
                <PhotoPreviewPage />
              </ProtectedRoute>
            }
          />

          {/* 12. Download Center */}
          <Route
            path="/downloads"
            element={
              <ProtectedRoute role="participant">
                <DownloadCenterPage />
              </ProtectedRoute>
            }
          />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
