import React, { useState } from 'react';
import { Users, Play, Clock3, Filter, Download, X, ExternalLink, Mail, ShieldCheck } from 'lucide-react';
import { api, API_BASE } from '../utils/api';

export default function LinkedinScraper({ onJob, jobs }) {
  const [showSettings, setShowSettings] = useState(false);
  const [liQuery, setLiQuery] = useState('Marketing Managers Bangalore');
  const [liMax, setLiMax] = useState(30);
  const [liLocation, setLiLocation] = useState('');
  const [liIndustry, setLiIndustry] = useState('');
  const [liTitles, setLiTitles] = useState('');
  const [busy, setBusy] = useState(false);
  const [modalJob, setModalJob] = useState(null);

  async function startScrape() {
    setBusy(true);
    try {
      const res = await api('/api/generate-leads', {
        method: 'POST',
        body: JSON.stringify({
          query: liQuery,
          max_results: Number(liMax),
          location: liLocation,
          industry: liIndustry,
          title_keywords: liTitles
        })
      });
      onJob(res.job_id);
      setShowSettings(false);
    } catch (e) {
      alert(e.message);
    } finally {
      setBusy(false);
    }
  }

  function downloadCSV(data, filename) {
    if (!data || data.length === 0) return;
    const headers = Object.keys(data[0]);
    const rows = data.map(r => headers.map(h => `"${(r[h] || '').replace(/"/g, '""')}"`));
    const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  const liJobs = jobs.filter(j => j.job_id.startsWith('job_'));

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>LinkedIn Scraper</h1>
          <p>Extract targeted leads from LinkedIn search results.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowSettings(true)}>
          <Play size={14} /> Scrape Data
        </button>
      </div>

      {/* Settings Modal */}
      {showSettings && (
        <div className="modal-overlay" onClick={() => !busy && setShowSettings(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: '520px', width: '90%' }}>
            <div className="modal-header">
              <div className="card-title"><Users size={18} color="#0077b5" /> LinkedIn Scraper Settings</div>
              <button className="btn btn-sm btn-ghost" onClick={() => !busy && setShowSettings(false)} disabled={busy}><X size={16} /></button>
            </div>
            <div className="modal-body">
              <div className="form-group">
                <label>Search Query</label>
                <input type="text" value={liQuery} onChange={e => setLiQuery(e.target.value)} placeholder="e.g. CEO in New York" />
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Location Filter</label>
                  <input type="text" value={liLocation} onChange={e => setLiLocation(e.target.value)} placeholder="e.g. Bangalore" />
                </div>
                <div className="form-group">
                  <label>Industry Filter</label>
                  <input type="text" value={liIndustry} onChange={e => setLiIndustry(e.target.value)} placeholder="e.g. Real Estate" />
                </div>
              </div>
              <div className="form-group">
                <label><Filter size={12} /> Title Keywords (comma-separated)</label>
                <input type="text" value={liTitles} onChange={e => setLiTitles(e.target.value)} placeholder="e.g. CEO, Founder, Director, VP" />
              </div>
              <div className="form-group">
                <label>Max Results</label>
                <input type="number" value={liMax} onChange={e => setLiMax(e.target.value)} />
              </div>
              <button className="btn btn-primary" onClick={startScrape} disabled={busy} style={{ marginTop: '12px', width: '100%' }}>
                <Play size={14} /> {busy ? 'Scraping...' : 'Start Scraping'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Job History */}
      <div className="card">
        <div className="card-header">
          <div className="card-title"><Clock3 size={18} /> LinkedIn Scrape Jobs</div>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Click a completed job to view results</span>
        </div>
        <div className="table-container">
          <table>
            <thead>
              <tr><th>Job ID</th><th>Progress</th><th>Results</th><th>Status</th></tr>
            </thead>
            <tbody>
              {liJobs.map(j => {
                const r = j.results;
                return (
                  <tr key={j.job_id}
                      onClick={() => j.status === 'completed' ? setModalJob(j) : null}
                      style={{ cursor: j.status === 'completed' ? 'pointer' : 'default' }}>
                    <td><code style={{ fontSize: '11px' }}>{j.job_id}</code></td>
                    <td style={{ fontSize: '12px' }}>{j.progress}</td>
                    <td style={{ fontSize: '12px' }}>
                      {r ? `${r.total || 0} profiles` : '-'}
                    </td>
                    <td><span className={`badge ${j.status === 'completed' ? 'badge-success' : 'badge-warning'}`}>{j.status === 'completed' ? '✅ Completed' : j.status}</span></td>
                  </tr>
                );
              })}
              {liJobs.length === 0 && (
                <tr><td colSpan="4" style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No jobs yet — click "Scrape Data" to start</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Results Modal */}
      {modalJob && (
        <div className="modal-overlay" onClick={() => setModalJob(null)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: '800px', width: '90%' }}>
            <div className="modal-header">
              <div>
                <h3>Job Details</h3>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: '2px 0 0' }}>
                  {modalJob.job_id} — {modalJob.progress}
                </p>
              </div>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                <button className="btn btn-sm btn-ghost" onClick={() => setModalJob(null)}><X size={16} /></button>
              </div>
            </div>
            <div className="modal-body">
              <p style={{ color: 'var(--text-muted)', fontSize: '13px' }}>
                {modalJob.results ? `${modalJob.results.total} profiles scraped` : 'No detailed results available for this job.'}
              </p>
              {modalJob.results?.saved > 0 && (
                <p style={{ fontSize: '13px' }}>💾 {modalJob.results.saved} saved to database</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
