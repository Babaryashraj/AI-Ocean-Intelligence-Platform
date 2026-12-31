import { Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell.jsx';
import DashboardPage from './pages/DashboardPage.jsx';
import MarineMapPage from './pages/MarineMapPage.jsx';
import DebrisDetectionPage from './pages/DebrisDetectionPage.jsx';
import OilSpillPage from './pages/OilSpillPage.jsx';
import HabDetectionPage from './pages/HabDetectionPage.jsx';
import CoralReefPage from './pages/CoralReefPage.jsx';
import CoralBleachingPage from './pages/CoralBleachingPage.jsx';
import CoralHealthPage from './pages/CoralHealthPage.jsx';
import MarineAnimalsPage from './pages/MarineAnimalsPage.jsx';
import VesselsPage from './pages/VesselsPage.jsx';
import IllegalFishingPage from './pages/IllegalFishingPage.jsx';
import WeatherPage from './pages/WeatherPage.jsx';
import HistoryPage from './pages/HistoryPage.jsx';
import SettingsPage from './pages/SettingsPage.jsx';
import NotFoundPage from './pages/NotFoundPage.jsx';
import EnvironmentalIntelligencePage from './pages/EnvironmentalIntelligencePage.jsx';
import AIReportCenterPage from './pages/AIReportCenterPage.jsx';
import GovernmentWorkflowPage from './pages/GovernmentWorkflowPage.jsx';
import GovernmentPortalPage from './pages/GovernmentPortalPage.jsx';
import MarineGuidePage from './pages/MarineGuidePage.jsx';
import DataIngestionPage from './pages/DataIngestionPage.jsx';
import { IdentityProvider } from './identity/IdentityContext.jsx';
import {
  GovernmentApplicationPage,
  GovernmentOfficerActivationPage,
  LoginPage,
  PasswordResetPage,
  PasswordResetRequestPage,
  PlatformAdminConsolePage,
  ProtectedPortalPage,
  PublicRegistrationPage,
  RequireAuth,
  ResearcherRegistrationPage,
  VerifyEmailPage,
} from './pages/IdentityPages.jsx';

export default function App() {
  return (
    <IdentityProvider>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register/public" element={<PublicRegistrationPage />} />
          <Route path="/register/researcher" element={<ResearcherRegistrationPage />} />
          <Route path="/government/apply" element={<GovernmentApplicationPage />} />
          <Route path="/government/activate" element={<GovernmentOfficerActivationPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/password-reset" element={<PasswordResetRequestPage />} />
          <Route path="/password-reset/complete" element={<PasswordResetPage />} />
          <Route
            path="/portal"
            element={
              <RequireAuth>
                <ProtectedPortalPage />
              </RequireAuth>
            }
          />
          <Route
            path="/government"
            element={
              <RequireAuth
                roles={[
                  'government_admin',
                  'government_officer',
                  'field_officer',
                  'resolution_verifier',
                  'platform_admin',
                ]}
              >
                <GovernmentPortalPage />
              </RequireAuth>
            }
          />
          <Route
            path="/admin/organizations"
            element={
              <RequireAuth roles={['platform_admin']}>
                <PlatformAdminConsolePage />
              </RequireAuth>
            }
          />
          <Route path="/" element={<DashboardPage />} />
        <Route path="/marine-map" element={<MarineMapPage />} />
        <Route path="/debris-detection" element={<DebrisDetectionPage />} />
        <Route path="/oil-spill" element={<OilSpillPage />} />
        <Route path="/hab-detection" element={<HabDetectionPage />} />
        <Route path="/coral-reef" element={<CoralReefPage />} />
        <Route path="/coral-bleaching" element={<CoralBleachingPage />} />
        <Route path="/coral-health" element={<CoralHealthPage />} />
        <Route path="/marine-animals" element={<MarineAnimalsPage />} />
        <Route path="/vessels" element={<VesselsPage />} />
        <Route path="/illegal-fishing" element={<IllegalFishingPage />} />
        <Route path="/weather" element={<WeatherPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/environmental-intelligence" element={<EnvironmentalIntelligencePage />} />
        <Route path="/ai-report-center" element={<AIReportCenterPage />} />
        <Route path="/government-submissions" element={<GovernmentWorkflowPage mode="submissions" />} />
        <Route path="/case-tracking" element={<GovernmentWorkflowPage mode="cases" />} />
        <Route path="/marine-guide" element={<MarineGuidePage />} />
        <Route path="/data-ingestion" element={<DataIngestionPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </IdentityProvider>
  );
}
