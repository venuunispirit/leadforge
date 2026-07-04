import React, { useState, useRef, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, RefreshCw, Zap } from 'lucide-react';
import { useData } from '../context/DataContext';

export default function Topbar() {
  const { leads, campaigns, jobs } = useData();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState(null);
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  const search = useCallback((q) => {
    if (!q || q.length < 2) { setResults(null); return; }
    const lower = q.toLowerCase();

    const matchedLeads = leads.filter(l =>
      (l.name || '').toLowerCase().includes(lower) ||
      (l.email || '').toLowerCase().includes(lower) ||
      (l.company || '').toLowerCase().includes(lower) ||
      (l.position || '').toLowerCase().includes(lower)
    ).slice(0, 8);

    const matchedCampaigns = campaigns.filter(c =>
      (c.name || '').toLowerCase().includes(lower) ||
      (c.subject || '').toLowerCase().includes(lower)
    ).slice(0, 5);

    const matchedJobs = jobs.filter(j =>
      (j.job_id || '').toLowerCase().includes(lower) ||
      (j.progress || '').toLowerCase().includes(lower)
    ).slice(0, 5);

    setResults({ leads: matchedLeads, campaigns: matchedCampaigns, jobs: matchedJobs });
  }, [leads, campaigns, jobs]);

  useEffect(() => { search(query); }, [query, search]);

  useEffect(() => {
    const handler = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const totalResults = results ? results.leads.length + results.campaigns.length + results.jobs.length : 0;

  return (
    <div className="floating-pill" ref={ref}>
      <div className="pill-search">
        <Search size={16} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
        <input
          type="text"
          placeholder="Search leads, campaigns, jobs..."
          value={query}
          onChange={e => { setQuery(e.target.value); setOpen(true); }}
          onFocus={() => setOpen(true)}
        />
        {query && (
          <span className="pill-count">{totalResults}</span>
        )}

        {open && results && totalResults > 0 && (
          <div className="search-results-dropdown">
            {results.leads.length > 0 && (
              <>
                <div className="search-section-title">Leads</div>
                {results.leads.map(l => (
                  <div key={l.id} className="search-item" onClick={() => { navigate('/database'); setOpen(false); setQuery(''); }}>
                    <div>
                      <div className="search-item-name">{l.name || 'Unknown'}</div>
                      <div className="search-item-meta">{l.position} {l.company ? `@ ${l.company}` : ''}</div>
                    </div>
                  </div>
                ))}
              </>
            )}
            {results.campaigns.length > 0 && (
              <>
                <div className="search-section-title">Campaigns</div>
                {results.campaigns.map(c => (
                  <div key={c.id} className="search-item" onClick={() => { navigate('/campaigns'); setOpen(false); setQuery(''); }}>
                    <div>
                      <div className="search-item-name">{c.name}</div>
                      <div className="search-item-meta">{c.subject}</div>
                    </div>
                  </div>
                ))}
              </>
            )}
            {results.jobs.length > 0 && (
              <>
                <div className="search-section-title">Jobs</div>
                {results.jobs.map(j => (
                  <div key={j.job_id} className="search-item" onClick={() => { navigate('/logs'); setOpen(false); setQuery(''); }}>
                    <div>
                      <div className="search-item-name">{j.job_id}</div>
                      <div className="search-item-meta">{j.progress}</div>
                    </div>
                  </div>
                ))}
              </>
            )}
          </div>
        )}
        {open && results && query.length >= 2 && totalResults === 0 && (
          <div className="search-results-dropdown">
            <div className="search-empty">No results for "{query}"</div>
          </div>
        )}
      </div>

      <div className="pill-divider" />

      <div className="pill-actions">
        <button className="btn btn-ghost btn-sm" onClick={() => window.location.reload()} title="Sync data">
          <RefreshCw size={14} />
        </button>
        <div className="pill-status">
          <div className="dot online" style={{ width: 6, height: 6 }}></div>
          Live
        </div>
      </div>
    </div>
  );
}
