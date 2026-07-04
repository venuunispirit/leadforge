import React, { useState } from 'react';
import { Camera, Play, Clock3, Download, X } from 'lucide-react';
import { api, API_BASE } from '../utils/api';

export default function InstagramScraper({ onJob, jobs }) {
  const [showSettings, setShowSettings] = useState(false);
  const [inTopic, setInTopic] = useState('fitness');
  const [inLoc, setInLoc] = useState('bangalore');
  const [minFollowers, setMinFollowers] = useState(1000);
  const [maxFollowers, setMaxFollowers] = useState(100000);
  const [inMax, setInMax] = useState(50);
  const [busy, setBusy] = useState(false);
  const [modalJob, setModalJob] = useState(null);

  async function startScrape() {
    setBusy(true);
    try {
      const res = await api('/api/scrape-instagram', {
        method: 'POST',
        body: JSON.stringify({
          topic: inTopic, location: inLoc,
          min_followers: Number(minFollowers),
          max_followers: Number(maxFollowers),
          max_profiles: Number(inMax)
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

  const instaJobs = jobs.filter(j => j.job_id.startsWith('insta_'));

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Instagram Scraper</h1>
          <p>Find influencers and potential leads via Instagram niche searches.</p>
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
              <div className="card-title"><Camera size={18} color="#e1306c" /> Instagram Scraper Settings</div>
              <button className="btn btn-sm btn-ghost" onClick={() => !busy && setShowSettings(false)} disabled={busy}><X size={16} /></button>
            </div>
            <div className="modal-body">
              <div className="form-row">
                <div className="form-group">
                  <label>Topic / Niche</label>
                  <input type="text" value={inTopic} onChange={e => setInTopic(e.target.value)} placeholder="e.g. real estate" />
                </div>
                <div className="form-group">
                  <label>Location</label>
                  <input type="text" value={inLoc} onChange={e => setInLoc(e.target.value)} placeholder="e.g. California" />
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Min Followers</label>
                  <input type="number" value={minFollowers} onChange={e => setMinFollowers(e.target.value)} placeholder="e.g. 1000" />
                </div>
                <div className="form-group">
                  <label>Max Followers</label>
                  <input type="number" value={maxFollowers} onChange={e => setMaxFollowers(e.target.value)} placeholder="e.g. 100000" />
                </div>
              </div>
              <div className="form-group">
                <label>Max Profiles</label>
                <input type="number" value={inMax} onChange={e => setInMax(e.target.value)} />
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
          <div className="card-title"><Clock3 size={18} /> Instagram Scrape Jobs</div>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Click a completed job to view results</span>
        </div>
        <div className="table-container">
          <table>
            <thead>
              <tr><th>Job ID</th><th>Progress</th><th>Results</th><th>Status</th></tr>
            </thead>
            <tbody>
              {instaJobs.map(j => {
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
              {instaJobs.length === 0 && (
                <tr><td colSpan="4" style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No jobs yet — click "Scrape Data" to start</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Results Modal */}
      {modalJob && (
        <div className="modal-overlay" onClick={() => setModalJob(null)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: '600px', width: '90%' }}>
            <div className="modal-header">
              <div>
                <h3>Job Details</h3>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: '2px 0 0' }}>{modalJob.job_id}</p>
              </div>
              <button className="btn btn-sm btn-ghost" onClick={() => setModalJob(null)}><X size={16} /></button>
            </div>
            <div className="modal-body">
              <p style={{ color: 'var(--text-muted)', fontSize: '13px' }}>
                {modalJob.results ? `${modalJob.results.total} profiles scraped` : 'No details available.'}
              </p>
              {modalJob.results?.saved > 0 && <p style={{ fontSize: '13px' }}>💾 {modalJob.results.saved} saved to database</p>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
