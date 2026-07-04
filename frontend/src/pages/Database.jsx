import React, { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldCheck, Download, Search, Mail, Filter, Send } from 'lucide-react';
import { moneyNumber, API_BASE, api } from '../utils/api';

export default function Database({ leads, selectedIds, setSelectedIds, onVerifySelected, onJob }) {
  const navigate = useNavigate();
  const [discovering, setDiscovering] = useState(false);
  const [sourceFilter, setSourceFilter] = useState('all');

  const sources = useMemo(() => {
    const s = new Set(leads.map(l => l.source).filter(Boolean));
    return ['all', ...Array.from(s).sort()];
  }, [leads]);

  const filteredLeads = useMemo(() => {
    if (sourceFilter === 'all') return leads;
    return leads.filter(l => l.source === sourceFilter);
  }, [leads, sourceFilter]);

  const toggle = (id) => setSelectedIds(prev => prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]);
  const toggleAll = () => setSelectedIds(selectedIds.length === filteredLeads.length ? [] : filteredLeads.map(l => l.id));

  const unknownCount = leads.filter(l => (l.email || '').includes('@unknown.com')).length;
  const joinCount = leads.filter(l => (l.email || '').includes('join.linkedin')).length;
  const noEmailCount = leads.filter(l => !l.email).length;
  const needsFix = unknownCount + joinCount + noEmailCount;

  async function discoverEmails() {
    setDiscovering(true);
    try {
      const ids = selectedIds.length > 0 ? selectedIds : undefined;
      const res = await api('/api/discover-emails', {
        method: 'POST',
        body: JSON.stringify({ lead_ids: ids || [] })
      });
      if (res.job_id) onJob(res.job_id);
      alert(`Email discovery started! Processing ${ids ? ids.length : 'all bad'} leads. Check job status.`);
    } catch (e) {
      alert(e.message);
    }
    setDiscovering(false);
  }

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Lead Database</h1>
          <p>{moneyNumber(leads.length)} profiles available in your pool.</p>
        </div>
        <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
          <button className="btn btn-primary" onClick={discoverEmails} disabled={discovering}>
            <Search size={14} /> {discovering ? 'Discovering...' : `Discover Emails${needsFix > 0 ? ` (${needsFix})` : ''}`}
          </button>
          <button className="btn btn-secondary" disabled={!selectedIds.length} onClick={onVerifySelected}>
            <ShieldCheck size={14} /> Verify Selected
          </button>
          <button className="btn btn-primary" disabled={!selectedIds.length} onClick={() => navigate('/campaigns', { state: { openComposer: true } })}>
            <Send size={14} /> Send Campaign
          </button>
          <a className="btn btn-secondary" href={`${API_BASE}/api/export-csv`}>
            <Download size={14} /> Export CSV
          </a>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginLeft: '8px' }}>
            <Filter size={14} style={{ color: 'var(--text-muted)' }} />
            <select value={sourceFilter} onChange={e => { setSourceFilter(e.target.value); setSelectedIds([]); }}
                    style={{ fontSize: '13px', padding: '4px 8px', borderRadius: '6px', border: '1px solid var(--border)' }}>
              {sources.map(s => (
                <option key={s} value={s}>
                  {s === 'all' ? `All Sources (${leads.length})` : `${s} (${leads.filter(l => l.source === s).length})`}
                </option>
              ))}
            </select>
            <span style={{ fontSize: '12px', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
              Showing {filteredLeads.length}
            </span>
          </div>
        </div>
      </div>

      {needsFix > 0 && (
        <div className="card" style={{ borderLeft: '4px solid var(--warning)', background: '#fffbeb' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <Mail size={20} style={{ color: '#b45309' }} />
            <div>
              <div style={{ fontWeight: 700, fontSize: '14px' }}>{needsFix} leads need better emails</div>
              <div style={{ fontSize: '12px', color: '#92400e' }}>
                {unknownCount > 0 && `${unknownCount} have @unknown.com `}
                {joinCount > 0 && `${joinCount} have fake "join.linkedin" emails `}
                {noEmailCount > 0 && `${noEmailCount} have no email at all `}
                — Click "Discover Emails" to find real ones
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div className="table-container" style={{ border: 0, borderRadius: 0, maxHeight: 'calc(100vh - 380px)' }}>
          <table style={{ minWidth: '1000px' }}>
            <thead style={{ position: 'sticky', top: 0, zIndex: 5 }}>
              <tr>
                <th style={{ width: '40px' }}><input type="checkbox" checked={filteredLeads.length > 0 && selectedIds.length === filteredLeads.length} onChange={toggleAll} /></th>
                <th>Name</th>
                <th>Platform</th>
                <th>Phone</th>
                <th>Company</th>
                <th>Email</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredLeads.map(l => (
                <tr key={l.id}>
                  <td><input type="checkbox" checked={selectedIds.includes(l.id)} onChange={() => toggle(l.id)} /></td>
                  <td>
                    <div style={{ fontWeight: 700 }}>{l.name || '-'}</div>
                    <div style={{ fontSize: '11px', color: '#64748b' }}>{l.position}</div>
                  </td>
                  <td><span className={`platform-tag tag-${l.source || 'linkedin'}`}>{l.source || 'linkedin'}</span></td>
                  <td>
                    {l.phone ? (
                      <span style={{ color: '#22c55e', fontWeight: 600, fontSize: '12px' }}>{l.phone}</span>
                    ) : (
                      <span style={{ color: '#94a3b8', fontSize: '12px' }}>-</span>
                    )}
                  </td>
                  <td>{l.company}</td>
                  <td style={{
                    color: (l.email || '').includes('@unknown.com') || (l.email || '').includes('join.linkedin')
                      ? 'var(--danger)' : 'var(--text-main)',
                    fontWeight: (l.email || '').includes('@unknown.com') || (l.email || '').includes('join.linkedin')
                      ? 600 : 400
                  }}>
                    {l.email || <span style={{ color: 'var(--text-muted)' }}>No email</span>}
                  </td>
                  <td>
                    {l.email_verified 
                      ? <span className="badge badge-success">Verified</span> 
                      : <span className="badge badge-warning">{l.verification_status || 'Unverified'}</span>
                    }
                  </td>
                </tr>
              ))}
              {filteredLeads.length === 0 && (
                <tr><td colSpan="7" style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>No leads match this filter</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
