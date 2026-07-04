import React, { useState } from 'react';
import { MapPin, Play, Clock3, Navigation, Download, X } from 'lucide-react';
import { api } from '../utils/api';

export default function MapsScraper({ onJob, jobs }) {
  const [showSettings, setShowSettings] = useState(false);
  const [pincode, setPincode] = useState('560001');
  const [radius, setRadius] = useState(5000);
  const [category, setCategory] = useState('apartments');
  const [maxRadius, setMaxRadius] = useState(50000);
  const [minDistance, setMinDistance] = useState(0);
  const [maxDistance, setMaxDistance] = useState(6000);
  const [busy, setBusy] = useState(false);
  const [modalJob, setModalJob] = useState(null);

  const radiusOptions = [
    { value: 1000, label: '1 km' }, { value: 2000, label: '2 km' }, { value: 3000, label: '3 km' },
    { value: 5000, label: '5 km' }, { value: 10000, label: '10 km' }, { value: 20000, label: '20 km' },
  ];

  async function startScrape() {
    setBusy(true);
    try {
      const res = await api('/api/scrape-maps', {
        method: 'POST',
        body: JSON.stringify({
          pincode, query: category,
          radius: Number(radius),
          max_radius: Number(maxRadius),
          min_distance: Number(minDistance),
          max_distance: Number(maxDistance)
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

  function downloadResults(job) {
    const r = job.results;
    if (!r) return;
    const places = r.results || [];
    if (places.length === 0) return;
    const headers = ['Name', 'Address', 'Road Distance (km)', 'Road Duration (mins)', 'Rating'];
    const rows = places.map(p => [
      `"${(p.name || '').replace(/"/g, '""')}"`,
      `"${(p.address || '').replace(/"/g, '""')}"`,
      p.road_distance_km || '',
      p.road_duration_mins || '',
      p.rating || '',
    ]);
    const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `maps_${job.job_id}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const mapsJobs = jobs.filter(j => j.job_id.startsWith('maps_'));

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Google Maps Scraper</h1>
          <p>Find apartments & local businesses by pincode and radius with road distance.</p>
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
              <div className="card-title"><MapPin size={18} color="#ea4335" /> Maps Scraper Settings</div>
              <button className="btn btn-sm btn-ghost" onClick={() => !busy && setShowSettings(false)} disabled={busy}><X size={16} /></button>
            </div>
            <div className="modal-body">
              <div className="form-row">
                <div className="form-group">
                  <label>Pincode</label>
                  <input type="text" value={pincode} onChange={e => setPincode(e.target.value)} placeholder="e.g. 560001" />
                </div>
                <div className="form-group">
                  <label>Search Category</label>
                  <input type="text" value={category} onChange={e => setCategory(e.target.value)} placeholder="e.g. apartments" />
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Search Radius</label>
                  <select value={radius} onChange={e => setRadius(Number(e.target.value))} style={{ width: '100%', padding: '8px 12px', border: '1px solid var(--border)', borderRadius: '6px', background: '#fff' }}>
                    {radiusOptions.map(opt => (
                      <option key={opt.value} value={opt.value}>{opt.label}</option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label>Max Expand Radius</label>
                  <select value={maxRadius} onChange={e => setMaxRadius(Number(e.target.value))} style={{ width: '100%', padding: '8px 12px', border: '1px solid var(--border)', borderRadius: '6px', background: '#fff' }}>
                    <option value={10000}>10 km</option>
                    <option value={20000}>20 km</option>
                    <option value={30000}>30 km</option>
                    <option value={50000}>50 km</option>
                  </select>
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Min Distance</label>
                  <select value={minDistance} onChange={e => setMinDistance(Number(e.target.value))} style={{ width: '100%', padding: '8px 12px', border: '1px solid var(--border)', borderRadius: '6px', background: '#fff' }}>
                    <option value={0}>0 km</option>
                    <option value={500}>0.5 km</option>
                    <option value={1000}>1 km</option>
                    <option value={2000}>2 km</option>
                  </select>
                </div>
                <div className="form-group">
                  <label>Max Distance</label>
                  <select value={maxDistance} onChange={e => setMaxDistance(Number(e.target.value))} style={{ width: '100%', padding: '8px 12px', border: '1px solid var(--border)', borderRadius: '6px', background: '#fff' }}>
                    <option value={1000}>1 km</option>
                    <option value={3000}>3 km</option>
                    <option value={6000}>6 km</option>
                    <option value={10000}>10 km</option>
                  </select>
                </div>
              </div>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginTop: '4px' }}>
                If no results found in the search radius, radius will expand automatically up to the max limit.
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
          <div className="card-title"><Clock3 size={18} /> Maps Scrape Jobs</div>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Click a completed job to view results</span>
        </div>
        <div className="table-container">
          <table>
            <thead>
              <tr><th>Job ID</th><th>Progress</th><th>Results</th><th>Status</th></tr>
            </thead>
            <tbody>
              {mapsJobs.map(j => {
                const r = j.results;
                const count = r?.results?.length || r?.total || 0;
                return (
                  <tr key={j.job_id}
                      onClick={() => j.status === 'completed' && r ? setModalJob(j) : null}
                      style={{ cursor: j.status === 'completed' && r ? 'pointer' : 'default' }}>
                    <td><code style={{ fontSize: '11px' }}>{j.job_id}</code></td>
                    <td style={{ fontSize: '12px' }}>{j.progress}</td>
                    <td style={{ fontSize: '12px' }}>{count > 0 ? `${count} places` : '-'}</td>
                    <td><span className={`badge ${j.status === 'completed' ? 'badge-success' : 'badge-warning'}`}>{j.status === 'completed' ? '✅ Completed' : j.status}</span></td>
                  </tr>
                );
              })}
              {mapsJobs.length === 0 && (
                <tr><td colSpan="4" style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No jobs yet — click "Scrape Data" to start</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Results Modal */}
      {modalJob && (
        <div className="modal-overlay" onClick={() => setModalJob(null)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: '900px', width: '90%' }}>
            <div className="modal-header">
              <div>
                <h3>Maps Results — {modalJob.job_id}</h3>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: '2px 0 0' }}>{modalJob.progress}</p>
              </div>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                <button className="btn btn-sm btn-primary" onClick={() => downloadResults(modalJob)}>
                  <Download size={12} /> CSV
                </button>
                <button className="btn btn-sm btn-ghost" onClick={() => setModalJob(null)}><X size={16} /></button>
              </div>
            </div>
            <div className="modal-body" style={{ maxHeight: '60vh', overflow: 'auto' }}>
              {modalJob.results?.message && (
                <div style={{ padding: '8px 12px', background: '#fef3c7', borderRadius: '6px', marginBottom: '12px', fontSize: '13px', color: '#92400e' }}>
                  {modalJob.results.message}
                </div>
              )}

              {modalJob.results?.nearest && (
                <div style={{ padding: '12px 0', borderBottom: '1px solid var(--border)', marginBottom: '12px' }}>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Nearest Result</div>
                  <div style={{ fontWeight: 700 }}>{modalJob.results.nearest.name}</div>
                  <div style={{ fontSize: '13px', color: 'var(--text-muted)' }}>{modalJob.results.nearest.address}</div>
                  <div style={{ display: 'flex', gap: '16px', marginTop: '4px' }}>
                    <span style={{ fontSize: '13px', color: '#ea4335' }}>
                      <Navigation size={12} /> {modalJob.results.nearest.road_distance_km} km by road
                    </span>
                    {modalJob.results.nearest.road_duration_mins && (
                      <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
                        ~{modalJob.results.nearest.road_duration_mins} mins drive
                      </span>
                    )}
                  </div>
                </div>
              )}

              {modalJob.results?.results?.length > 0 && (
                <div className="table-container" style={{ border: 0, borderRadius: 0 }}>
                  <table style={{ minWidth: '600px' }}>
                    <thead style={{ position: 'sticky', top: 0, background: 'var(--card-bg)' }}>
                      <tr><th>Name</th><th>Address</th><th>Road Distance</th><th>Rating</th></tr>
                    </thead>
                    <tbody>
                      {modalJob.results.results.map((p, i) => (
                        <tr key={p.place_id || i}>
                          <td style={{ fontWeight: 700 }}>{p.name}</td>
                          <td style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{p.address}</td>
                          <td>{p.road_distance_km ? <span style={{ color: '#ea4335' }}><Navigation size={12} /> {p.road_distance_km} km</span> : '-'}</td>
                          <td>{p.rating ? `${p.rating}/5` : '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {(!modalJob.results?.results || modalJob.results.results.length === 0) && (
                <p style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No detailed results available.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
