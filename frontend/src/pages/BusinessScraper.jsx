import React, { useState, useMemo } from 'react';
import { Store, Play, Clock3, Phone, Globe, MapPin, Map, Download, X, ExternalLink, Navigation, Home, UtensilsCrossed, Building2 } from 'lucide-react';
import { api, API_BASE } from '../utils/api';

const SUGGESTED_SOURCES = {
  property: { keywords: ['apartment', 'flat', 'property', 'house', 'villa', 'plot', 'land', 'real estate', 'rental', 'bhk', 'studio', 'penthouse'], sources: 'Commonfloor.com', icon: Building2 },
  restaurant: { keywords: ['restaurant', 'cafe', 'food', 'dining', 'bakery', 'pizza', 'burger', 'biryani', 'coffee', 'bar', 'pub', 'hotel', 'breakfast'], sources: 'Zomato, Swiggy + Google Maps', icon: UtensilsCrossed },
};

export default function BusinessScraper({ onJob, jobs }) {
  const [showSettings, setShowSettings] = useState(false);
  const [query, setQuery] = useState('restaurants');
  const [location, setLocation] = useState('yelahanka bangalore');
  const [gmapsUrl, setGmapsUrl] = useState('');
  const [radius, setRadius] = useState(5);
  const [maxResults, setMaxResults] = useState(100);
  const [busy, setBusy] = useState(false);
  const [modalJob, setModalJob] = useState(null);
  const [tab, setTab] = useState('businesses');

  const detectedSources = useMemo(() => {
    const q = query.toLowerCase();
    let biz = 'Google Maps';
    let props = '';
    if (SUGGESTED_SOURCES.restaurant.keywords.some(k => q.includes(k))) {
      biz = 'Google Maps + Zomato + Swiggy';
    }
    if (SUGGESTED_SOURCES.property.keywords.some(k => q.includes(k))) {
      props = '99acres, NoBroker, MagicBricks';
    }
    return { business: biz, property: props };
  }, [query]);

  async function startScrape() {
    setBusy(true);
    try {
      const body = {
        query: query || 'restaurants',
        radius: Number(radius),
        max_results: Number(maxResults),
      };
      if (gmapsUrl.trim()) {
        body.gmaps_url = gmapsUrl.trim();
      } else {
        body.location = location || 'bangalore';
      }
      const res = await api('/api/scrape-businesses', {
        method: 'POST',
        body: JSON.stringify(body),
      });
      onJob(res.job_id);
      setShowSettings(false);
    } catch (e) {
      alert(e.message);
    } finally {
      setBusy(false);
    }
  }

  function downloadCSV(jobId) {
    window.open(`${API_BASE}/api/download-business-csv/${jobId}`, '_blank');
  }

  function downloadResultsAsCSV(items, filename, headers, fieldMap) {
    if (!items || items.length === 0) return;
    const rows = items.map(item => headers.map(h => `"${(item[fieldMap[h]] || '').replace(/"/g, '""')}"`));
    const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  const bizJobs = jobs.filter(j => j.job_id.startsWith('biz_'));

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Business Scraper</h1>
          <p>Find businesses &amp; properties with phone numbers, distances, and flat listings.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowSettings(true)}>
          <Play size={14} /> Scrape Data
        </button>
      </div>

      {/* Settings Modal */}
      {showSettings && (
        <div className="modal-overlay" onClick={() => !busy && setShowSettings(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: '560px', width: '90%' }}>
            <div className="modal-header">
              <div className="card-title"><Store size={18} color="#22c55e" /> Scraper Settings</div>
              <button className="btn btn-sm btn-ghost" onClick={() => !busy && setShowSettings(false)} disabled={busy}><X size={16} /></button>
            </div>
            <div className="modal-body" style={{ maxHeight: '70vh', overflow: 'auto' }}>
              <div className="form-group">
                <label>Search Keywords</label>
                <input type="text" value={query} onChange={e => setQuery(e.target.value)} placeholder="e.g. apartments, flats, restaurants" />
              </div>
              <div className="form-group">
                <label><Globe size={12} /> Google Maps URL (optional — uses this as search center)</label>
                <input type="text" value={gmapsUrl} onChange={e => setGmapsUrl(e.target.value)}
                  placeholder="https://www.google.com/maps/@12.9715,77.5945,15z" style={{ fontSize: '12px', fontFamily: 'monospace' }} />
                <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginTop: '2px' }}>
                  Leave empty to search by location name below
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Location / Area</label>
                  <input type="text" value={location} onChange={e => setLocation(e.target.value)}
                    placeholder="e.g. yelahanka bangalore" disabled={!!gmapsUrl.trim()} />
                </div>
                <div className="form-group">
                  <label><Navigation size={12} /> Radius (km)</label>
                  <input type="number" value={radius} onChange={e => setRadius(e.target.value)} min="0" placeholder="0 = no limit" />
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Max Results</label>
                  <input type="number" value={maxResults} onChange={e => setMaxResults(e.target.value)} min="1" max="500" />
                </div>
              </div>

              {/* Auto-detected sources indicator */}
              <div style={{ background: '#f8fafc', borderRadius: '8px', padding: '10px', fontSize: '12px', marginTop: '4px' }}>
                <div style={{ fontWeight: 600, marginBottom: '6px', color: 'var(--text)' }}>Auto-detected sources based on keywords:</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <Store size={13} color="#22c55e" />
                    <span style={{ color: 'var(--text-muted)' }}>Business:</span>
                    <span style={{ fontWeight: 600, color: 'var(--text)' }}>{detectedSources.business}</span>
                  </div>
                  {detectedSources.property && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <Home size={13} color="#ea580c" />
                      <span style={{ color: 'var(--text-muted)' }}>Properties:</span>
                      <span style={{ fontWeight: 600, color: 'var(--text)' }}>{detectedSources.property}</span>
                    </div>
                  )}
                </div>
              </div>

              {gmapsUrl.trim() && (
                <div style={{ padding: '8px', background: '#f0fdf4', borderRadius: '6px', fontSize: '12px', color: '#166534', marginTop: '8px' }}>
                  <Map size={14} /> Using URL coordinates as search center. Results will show distance from this point.
                </div>
              )}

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
          <div className="card-title"><Clock3 size={18} /> Business Scrape Jobs</div>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Click a completed job to view results</span>
        </div>
        <div className="table-container">
          <table>
            <thead>
              <tr><th>Job ID</th><th>Progress</th><th>Results</th><th>Properties</th><th>Status</th></tr>
            </thead>
            <tbody>
              {bizJobs.map(j => {
                const r = j.results;
                return (
                  <tr key={j.job_id}
                      onClick={() => j.status === 'completed' && r ? setModalJob(j) : null}
                      style={{ cursor: j.status === 'completed' && r ? 'pointer' : 'default' }}>
                    <td><code style={{ fontSize: '11px' }}>{j.job_id}</code></td>
                    <td style={{ fontSize: '12px' }}>{j.progress}</td>
                    <td style={{ fontSize: '12px' }}>
                      {r ? `${r.total} biz · ${r.with_phones || 0} 📞 · ${r.with_distance || 0}📍` : '-'}
                    </td>
                    <td style={{ fontSize: '12px' }}>
                      {r?.total_properties ? `${r.total_properties} 🏠` : '-'}
                    </td>
                    <td><span className={`badge ${j.status === 'completed' ? 'badge-success' : 'badge-warning'}`}>{j.status === 'completed' ? '✅ Completed' : j.status}</span></td>
                  </tr>
                );
              })}
              {bizJobs.length === 0 && (
                <tr><td colSpan="5" style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No jobs yet — click "Scrape Data" to start</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Results Modal */}
      {modalJob && (
        <div className="modal-overlay" onClick={() => setModalJob(null)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: '1000px', width: '92%' }}>
            <div className="modal-header">
              <div>
                <h3>Scraped Results</h3>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: '2px 0 0' }}>
                  {modalJob.job_id} — {modalJob.progress}
                </p>
              </div>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                <button className="btn btn-sm btn-primary" onClick={() => downloadCSV(modalJob.job_id)}>
                  <Download size={12} /> CSV
                </button>
                <button className="btn btn-sm btn-ghost" onClick={() => setModalJob(null)}><X size={16} /></button>
              </div>
            </div>
            <div className="modal-body" style={{ maxHeight: '65vh', overflow: 'auto' }}>
              {/* Tab switcher */}
              <div style={{ display: 'flex', gap: '8px', marginBottom: '12px', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <button className={`btn btn-sm ${tab === 'businesses' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setTab('businesses')}>
                  <Store size={14} /> Businesses ({modalJob.results?.total || 0})
                </button>
                {modalJob.results?.total_properties > 0 && (
                  <button className={`btn btn-sm ${tab === 'properties' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setTab('properties')}>
                    <Home size={14} /> Properties ({modalJob.results?.total_properties || 0})
                  </button>
                )}
              </div>

              {tab === 'businesses' && (
                <>
                  <div style={{ display: 'flex', gap: '12px', marginBottom: '12px', flexWrap: 'wrap' }}>
                    <span className="badge badge-success">📞 {modalJob.results?.with_phones || 0} with phone</span>
                    <span className="badge badge-info">📍 {modalJob.results?.with_distance || 0} with distance</span>
                    <span className="badge badge-info">🆕 {modalJob.results?.saved || 0} new + {modalJob.results?.existing_kept || 0} existing</span>
                    <button className="btn btn-sm btn-secondary" onClick={() =>
                      downloadResultsAsCSV(modalJob.results?.businesses, `${modalJob.job_id}_businesses.csv`,
                        ['Name', 'Phone', 'Address', 'GMaps URL', 'Distance (km)', 'Lat', 'Lng'],
                        { 'Name': 'name', 'Phone': 'phone', 'Address': 'address', 'GMaps URL': 'gmaps_url', 'Distance (km)': 'distance_km', 'Lat': 'lat', 'Lng': 'lng' })
                    }>
                      <Download size={12} /> Export CSV
                    </button>
                  </div>
                  <ResultsTable businesses={modalJob.results?.businesses} />
                </>
              )}

              {tab === 'properties' && (
                <>
                  <div style={{ display: 'flex', gap: '12px', marginBottom: '12px' }}>
                    <span className="badge badge-info">🏠 {modalJob.results?.total_properties || 0} listings</span>
                    <button className="btn btn-sm btn-secondary" onClick={() =>
                      downloadResultsAsCSV(modalJob.results?.properties, `${modalJob.job_id}_properties.csv`,
                        ['Business', 'Flat/Unit', 'Project', 'Price', 'BHK', 'Source', 'URL'],
                        { 'Business': 'business_name', 'Flat/Unit': 'flat_no', 'Project': 'project_name', 'Price': 'price', 'BHK': 'bhk', 'Source': 'source_website', 'URL': 'source_url' })
                    }>
                      <Download size={12} /> Export CSV
                    </button>
                  </div>
                  <PropertyTable properties={modalJob.results?.properties} />
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function ResultsTable({ businesses }) {
  return (
    <div className="table-container" style={{ border: 0, borderRadius: 0 }}>
      <table style={{ minWidth: '800px' }}>
        <thead style={{ position: 'sticky', top: 0, zIndex: 2, background: 'var(--card-bg)' }}>
          <tr><th>#</th><th>Name</th><th>Phone</th><th>Address</th><th>Dist</th><th>GMaps</th></tr>
        </thead>
        <tbody>
          {businesses && businesses.length > 0 ? businesses.map((b, i) => (
            <tr key={i}>
              <td style={{ color: 'var(--text-muted)', fontSize: '12px' }}>{i + 1}</td>
              <td style={{ fontWeight: 700 }}>
                {b.name}
                {b.website && (
                  <a href={b.website} target="_blank" rel="noopener noreferrer" style={{ marginLeft: '6px', color: '#3b82f6', fontSize: '11px' }}>
                    <ExternalLink size={12} />
                  </a>
                )}
              </td>
              <td>{b.phone ? <span style={{ color: '#22c55e', fontWeight: 600, fontSize: '12px' }}><Phone size={12} /> {b.phone}</span> : <span style={{ color: '#94a3b8' }}>-</span>}</td>
              <td style={{ fontSize: '11px', color: 'var(--text-muted)', maxWidth: '200px', overflow: 'hidden', textOverflow: 'ellipsis' }}>{b.address || '-'}</td>
              <td style={{ fontSize: '12px' }}>
                {b.distance_km ? (
                  <span style={{ color: '#ea4335', fontWeight: 600 }}>
                    <Navigation size={12} /> {b.distance_km} km
                  </span>
                ) : '-'}
              </td>
              <td>
                {b.gmaps_url ? (
                  <a href={b.gmaps_url} target="_blank" rel="noopener noreferrer" style={{ color: '#34a853', fontSize: '11px' }}>
                    <Map size={12} /> View
                  </a>
                ) : '-'}
              </td>
            </tr>
          )) : (
            <tr><td colSpan="6" style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No results</td></tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function PropertyTable({ properties }) {
  return (
    <div className="table-container" style={{ border: 0, borderRadius: 0 }}>
      <table style={{ minWidth: '700px' }}>
        <thead style={{ position: 'sticky', top: 0, zIndex: 2, background: 'var(--card-bg)' }}>
          <tr><th>#</th><th>Business</th><th>Flat/Unit</th><th>Price</th><th>BHK</th><th>Source</th><th>URL</th></tr>
        </thead>
        <tbody>
          {properties && properties.length > 0 ? properties.map((p, i) => (
            <tr key={i}>
              <td style={{ color: 'var(--text-muted)', fontSize: '12px' }}>{i + 1}</td>
              <td style={{ fontWeight: 600, fontSize: '13px' }}>{p.business_name || '-'}</td>
              <td style={{ fontSize: '12px' }}>{p.flat_no || '-'}</td>
              <td style={{ fontSize: '12px', fontWeight: 600, color: '#ea580c' }}>{p.price || '-'}</td>
              <td style={{ fontSize: '12px' }}>{p.bhk || '-'}</td>
              <td><span className="badge badge-info">{p.source_website || '-'}</span></td>
              <td>
                {p.source_url ? (
                  <a href={p.source_url} target="_blank" rel="noopener noreferrer" style={{ color: '#3b82f6', fontSize: '11px' }}>
                    <ExternalLink size={12} /> Link
                  </a>
                ) : '-'}
              </td>
            </tr>
          )) : (
            <tr><td colSpan="7" style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No property listings</td></tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
