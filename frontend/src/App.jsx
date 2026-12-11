import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { ProtectedRoute } from './components/auth/ProtectedRoute';
import { RoleRoute } from './components/auth/RoleRoute';
import { Dashboard } from './pages/Dashboard';
import { FleetPage } from './pages/Fleet';
import { TripsPage } from './pages/Trips';
import { DriversPage } from './pages/Drivers';
import { AlertsPage } from './pages/Alerts';
import { AnalyticsPage } from './pages/Analytics';
import { VehicleHealthPage } from './pages/VehicleHealth';
import { MaintenancePage } from './pages/Maintenance';
import { SettingsPage } from './pages/Settings';
import { DigitalTwinLabPage } from './pages/DigitalTwinLab';
import { AssignedVehicle, CompanyAccess, PlatformDashboard } from './pages/AccessManagement';
import GetStarted from './pages/Introductionpage';
import Login from './pages/login';
import { AuthProvider } from './context/AuthContext';
import { FleetProvider } from './context/FleetContext';
import { TripsProvider } from './context/TripsContext';
import { TripDrawerProvider } from './context/TripDrawerContext';
import { LiveDataProvider } from './context/LiveDataContext';
import { useAuth } from './hooks/useAuth';
import { hasLegacyLiveAccess } from './utils/identity';

function FleetShell() {
  const { user } = useAuth();
  if (user.role === 'super_admin') return <Navigate to="/platform" replace />;
  if (user.role === 'truck') return <Navigate to="/assigned-vehicle" replace />;
  return (
    <LiveDataProvider key={user.user_id} liveEnabled={hasLegacyLiveAccess(user)}>
      <FleetProvider>
        <TripsProvider>
          <TripDrawerProvider>
            <AppShell />
          </TripDrawerProvider>
        </TripsProvider>
      </FleetProvider>
    </LiveDataProvider>
  );
}

function LegacyAdminPage({ children }) {
  const { canAccessSettings } = useAuth();
  return canAccessSettings ? children : <Navigate to="/dashboard" replace />;
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/" element={<GetStarted />} />
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Navigate to="/login" replace />} />
          <Route element={<ProtectedRoute />}>
            <Route element={<RoleRoute roles={['super_admin']} />}>
              <Route path="/platform" element={<PlatformDashboard />} />
            </Route>
            <Route element={<RoleRoute roles={['truck']} />}>
              <Route path="/assigned-vehicle" element={<AssignedVehicle />} />
            </Route>
            <Route element={<FleetShell />}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/fleet" element={<FleetPage />} />
              <Route path="/trips" element={<TripsPage />} />
              <Route path="/drivers" element={<DriversPage />} />
              <Route path="/alerts" element={<AlertsPage />} />
              <Route path="/analytics" element={<AnalyticsPage />} />
              <Route path="/vehicle-health" element={<VehicleHealthPage />} />
              <Route path="/maintenance" element={<MaintenancePage />} />
              <Route path="/settings" element={<LegacyAdminPage><SettingsPage /></LegacyAdminPage>} />
              <Route path="/digital-twin-lab" element={<LegacyAdminPage><DigitalTwinLabPage /></LegacyAdminPage>} />
              <Route element={<RoleRoute roles={['admin', 'sub_admin']} />}>
                <Route path="/team" element={<CompanyAccess />} />
              </Route>
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Route>
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
