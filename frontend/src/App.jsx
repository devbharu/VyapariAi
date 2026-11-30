import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import AppShell from './components/AppShell';
import { AssistantProvider } from './context/AssistantContext';
import { ConnectorsProvider } from './context/ConnectorsContext';
import { DashboardProvider } from './context/DashboardContext';
import { SettingsProvider } from './context/SettingsContext';
import AssistantPage from './pages/AssistantPage';
import DashboardPage from './pages/DashboardPage';
import IntegrationsPage from './pages/IntegrationsPage';
import LlmPage from './pages/LlmPage';
import Credit from './pages/dashboard/Credit';
import Expenses from './pages/dashboard/Expenses';
import Inventory from './pages/dashboard/Inventory';
import Overview from './pages/dashboard/Overview';
import Sales from './pages/dashboard/Sales';

export default function App() {
  return (
    <BrowserRouter>
      <SettingsProvider>
        <DashboardProvider>
          <ConnectorsProvider>
            <AssistantProvider>
              <Routes>
                <Route element={<AppShell />}>
                  <Route index element={<Navigate to="/assistant" replace />} />
                  <Route path="assistant" element={<AssistantPage />} />
                  <Route path="dashboard" element={<DashboardPage />}>
                    <Route index element={<Navigate to="overview" replace />} />
                    <Route path="overview" element={<Overview />} />
                    <Route path="inventory" element={<Inventory />} />
                    <Route path="sales" element={<Sales />} />
                    <Route path="credit" element={<Credit />} />
                    <Route path="expenses" element={<Expenses />} />
                  </Route>
                  <Route path="llm" element={<LlmPage />} />
                  <Route path="integrations" element={<IntegrationsPage />} />
                  <Route path="*" element={<Navigate to="/assistant" replace />} />
                </Route>
              </Routes>
            </AssistantProvider>
          </ConnectorsProvider>
        </DashboardProvider>
      </SettingsProvider>
    </BrowserRouter>
  );
}
