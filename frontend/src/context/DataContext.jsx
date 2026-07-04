import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api } from '../utils/api';

const DataContext = createContext(null);

export function DataProvider({ children }) {
  const [stats, setStats] = useState({});
  const [leads, setLeads] = useState([]);
  const [logs, setLogs] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [sends, setSends] = useState([]);
  const [verifyState, setVerifyState] = useState(null);
  const [smtp, setSmtp] = useState({});
  const [selectedIds, setSelectedIds] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    try {
      const [sData, lData, cData, snData, jData, vData, stData] = await Promise.all([
        api('/api/stats'),
        api('/api/logs?limit=100'),
        api('/api/email-campaigns'),
        api('/api/email-sends'),
        api('/api/jobs'),
        api('/api/email-verification-state'),
        api('/api/settings/smtp'),
      ]);
      setStats(sData.stats || {});
      setLogs(lData.logs || []);
      setCampaigns(cData.campaigns || []);
      setSends(snData.sends || []);
      setJobs(jData.jobs || []);
      setVerifyState(vData.state || null);
      setSmtp(stData.settings || {});
      setError('');

      if (leads.length === 0) {
        const leadsData = await api('/api/leads?limit=500');
        setLeads(leadsData.leads || []);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 5000);
    return () => clearInterval(timer);
  }, [loadData]);

  const refreshLeads = useCallback(async () => {
    try {
      const leadsData = await api('/api/leads?limit=500');
      setLeads(leadsData.leads || []);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  const value = {
    stats, leads, logs, jobs, campaigns, sends, verifyState, smtp, setSmtp,
    selectedIds, setSelectedIds, error, setError, loading,
    loadData, refreshLeads,
  };

  return <DataContext.Provider value={value}>{children}</DataContext.Provider>;
}

export function useData() {
  const ctx = useContext(DataContext);
  if (!ctx) throw new Error('useData must be used within DataProvider');
  return ctx;
}
