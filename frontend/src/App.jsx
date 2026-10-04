import React from 'react';
import { Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import Discovery from './pages/Discovery';
import LinkedinScraper from './pages/LinkedinScraper';
import InstagramScraper from './pages/InstagramScraper';
import MapsScraper from './pages/MapsScraper';
import BusinessScraper from './pages/BusinessScraper';
import Database from './pages/Database';
import Verification from './pages/Verification';
import Campaigns from './pages/Campaigns';
import Settings from './pages/Settings';
import Logs from './pages/Logs';
import BacklinkCreator from './pages/BacklinkCreator';
import { useData } from './context/DataContext';
import { api } from './utils/api';

export default function App() {
  const {
    stats, leads, logs, jobs, campaigns, sends, verifyState, smtp,
    selectedIds, setSelectedIds, error, setError, loadData,
  } = useData();

  const onJob = () => loadData();

  const onVerifySelected = async () => {
    try {
      await api('/api/verify-leads-db', { method: 'POST', body: JSON.stringify({ lead_ids: selectedIds }) });
      loadData();
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <Layout error={error}>
      <Routes>
        <Route path="/" element={<Dashboard stats={stats} campaigns={campaigns} />} />
        <Route path="/discovery" element={<Discovery stats={stats} />} />
        <Route path="/linkedin" element={<LinkedinScraper onJob={onJob} jobs={jobs} />} />
        <Route path="/instagram" element={<InstagramScraper onJob={onJob} jobs={jobs} />} />
        <Route path="/maps" element={<MapsScraper onJob={onJob} jobs={jobs} />} />
        <Route path="/business" element={<BusinessScraper onJob={onJob} jobs={jobs} />} />
        <Route
          path="/database"
          element={
            <Database
              leads={leads}
              selectedIds={selectedIds}
              setSelectedIds={setSelectedIds}
              onVerifySelected={onVerifySelected}
              onJob={onJob}
            />
          }
        />
        <Route path="/backlinks" element={<BacklinkCreator />} />
        <Route path="/verification" element={<Verification verifyState={verifyState} onJob={onJob} />} />
        <Route
          path="/campaigns"
          element={
            <Campaigns
              campaigns={campaigns}
              sends={sends}
              selectedIds={selectedIds}
              onJob={onJob}
              savedSmtp={smtp}
            />
          }
        />
        <Route path="/settings" element={<Settings smtp={smtp} />} />
        <Route path="/logs" element={<Logs logs={logs} />} />
      </Routes>
    </Layout>
  );
}
