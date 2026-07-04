import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { Plus, AlertCircle, Send, Eye, BarChart3, Mail, MousePointerClick, Users, ArrowRight, X, Clock } from 'lucide-react';
import { api } from '../utils/api';
import { useData } from '../context/DataContext';

export default function Campaigns() {
  const { campaigns, sends, selectedIds, smtp: savedSmtp, loadData } = useData();
  const navigate = useNavigate();
  const location = useLocation();
  const [showComposer, setShowComposer] = useState(location.state?.openComposer === true);
  const [subject, setSubject] = useState('Quick question for {company}');
  const [htmlBody, setHtmlBody] = useState('<p>Hi {name},</p><p>I saw your work at {company} and wanted to reach out.</p>');
  const [followupBody, setFollowupBody] = useState('<p>Hi {name},</p><p>Just following up on my previous note. Would love to chat.</p>');
  const [followupDelay, setFollowupDelay] = useState(24);
  const [smtpOverride, setSmtpOverride] = useState(null);
  const [previewCampaign, setPreviewCampaign] = useState(null);
  const [campaignSends, setCampaignSends] = useState([]);
  const [emailPreviewHtml, setEmailPreviewHtml] = useState('');
  const [showEmailPreview, setShowEmailPreview] = useState(false);
  const [loadingSends, setLoadingSends] = useState(false);

  const hasSmtp = savedSmtp && savedSmtp.host;

  async function loadCampaignSends(campaignId) {
    setLoadingSends(true);
    try {
      const res = await api(`/api/email-sends?campaign_id=${campaignId}`);
      setCampaignSends(res.sends || []);
    } catch (e) {
      console.error('Failed to load sends:', e);
    }
    setLoadingSends(false);
  }

  function openCampaignDetail(campaign) {
    setPreviewCampaign(campaign);
    loadCampaignSends(campaign.id);
  }

  function renderEmailPreview(campaign) {
    const sampleLead = {
      name: 'John Doe',
      company: 'Acme Corp',
      position: 'CEO',
      email: 'john@acme.com',
      first_name: 'John',
      search_query: 'CEO software',
      source: 'linkedin'
    };
    let preview = campaign.html_body || '';
    preview = preview.replace(/{name}/g, sampleLead.name);
    preview = preview.replace(/{first_name}/g, sampleLead.first_name);
    preview = preview.replace(/{company}/g, sampleLead.company);
    preview = preview.replace(/{position}/g, sampleLead.position);
    preview = preview.replace(/{email}/g, sampleLead.email);
    preview = preview.replace(/{search_query}/g, sampleLead.search_query);
    preview = preview.replace(/{platform}/g, sampleLead.source);
    setEmailPreviewHtml(preview);
    setShowEmailPreview(true);
  }

  async function sendCampaign() {
    try {
      const res = await api('/api/send-smtp-campaign', {
        method: 'POST',
        body: JSON.stringify({
          subject,
          htmlBody,
          followupSubject: `Re: ${subject}`,
          followupBody,
          followupDelayHours: Number(followupDelay),
          smtp: smtpOverride || {},
          campaignName: `Campaign ${new Date().toLocaleDateString()}`,
          leadSelection: { type: 'by_ids', leadIds: selectedIds }
        })
      });
      loadData();
      setShowComposer(false);
      alert('Campaign launched in background!');
    } catch (e) {
      alert(e.message);
    }
  }

  // Campaign detail modal
  if (previewCampaign) {
    const sentCount = previewCampaign.sent_count || previewCampaign.sends || 0;
    const opens = previewCampaign.opened_count || previewCampaign.opens || 0;
    const followups = previewCampaign.followup_sent_count || previewCampaign.followups || 0;
    const total = previewCampaign.total_recipients || 0;
    const openRate = sentCount > 0 ? ((opens / sentCount) * 100).toFixed(1) : '0';

    return (
      <div className="main-content">
        <div className="page-header">
          <div>
            <button className="btn btn-ghost btn-sm" onClick={() => setPreviewCampaign(null)} style={{ marginBottom: '8px' }}>
              ← Back to Campaigns
            </button>
            <h1>{previewCampaign.name}</h1>
              <p>{previewCampaign.status} · {sentCount} sent + {followups} follow-ups = {sentCount + followups} total</p>
          </div>
          <div style={{ display: 'flex', gap: '12px' }}>
            <button className="btn btn-secondary" onClick={() => renderEmailPreview(previewCampaign)}>
              <Eye size={14} /> Preview Email
            </button>
          </div>
        </div>

        <div className="grid-4">
          <div className="stat-card">
            <div className="stat-header">
              <div className="stat-icon" style={{ background: '#e0e7ff', color: 'var(--primary)' }}><Mail size={20} /></div>
            </div>
            <div className="stat-value">{sentCount + followups}</div>
            <div className="stat-label">Emails Sent ({sentCount} initial + {followups} follow-ups)</div>
          </div>
          <div className="stat-card">
            <div className="stat-header">
              <div className="stat-icon" style={{ background: '#dcfce7', color: 'var(--success)' }}><MousePointerClick size={20} /></div>
            </div>
            <div className="stat-value">{opens}</div>
            <div className="stat-label">Opens</div>
          </div>
          <div className="stat-card">
            <div className="stat-header">
              <div className="stat-icon" style={{ background: '#fef3c7', color: '#b45309' }}><ArrowRight size={20} /></div>
            </div>
            <div className="stat-value">{followups}</div>
            <div className="stat-label">Follow-ups Sent</div>
          </div>
          <div className="stat-card">
            <div className="stat-header">
              <div className="stat-icon" style={{ background: '#fee2e2', color: 'var(--danger)' }}><BarChart3 size={20} /></div>
            </div>
            <div className="stat-value">{openRate}%</div>
            <div className="stat-label">Open Rate</div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div className="card-title">Subject Line</div>
          </div>
          <div style={{ fontSize: '14px', color: 'var(--text-main)', fontWeight: 600 }}>{previewCampaign.subject}</div>
        </div>

        <div className="card">
          <div className="card-header">
            <div className="card-title">Email Recipients</div>
            <span className="stat-label">{campaignSends.length} records</span>
          </div>
          {loadingSends ? (
            <div style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>Loading...</div>
          ) : (
            <div className="table-container">
              <table>
                <thead>
                  <tr>
                    <th>Email</th>
                    <th>Name</th>
                    <th>Company</th>
                    <th>Status</th>
                    <th>Sent At</th>
                    <th>Opens</th>
                    <th>Follow-up</th>
                  </tr>
                </thead>
                <tbody>
                  {campaignSends.map(s => (
                    <tr key={s.id}>
                      <td style={{ fontWeight: 600 }}>{s.email}</td>
                      <td>{s.name}</td>
                      <td>{s.company}</td>
                      <td>
                        <span className={`badge ${s.status === 'sent' ? 'badge-success' : s.status === 'failed' ? 'badge-danger' : 'badge-warning'}`}>
                          {s.status}
                        </span>
                      </td>
                      <td style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{s.sent_at ? new Date(s.sent_at).toLocaleString() : '—'}</td>
                      <td>
                        {s.open_count > 0 ? (
                          <span className="badge badge-success">{s.open_count}×</span>
                        ) : (
                          <span style={{ color: 'var(--text-muted)' }}>—</span>
                        )}
                      </td>
                      <td>
                        {s.followup_sent_at ? (
                          <span className="badge badge-primary">Sent</span>
                        ) : s.followup_due_at ? (
                          <span className="badge badge-warning">Due</span>
                        ) : (
                          <span style={{ color: 'var(--text-muted)' }}>—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Campaigns</h1>
          <p>Track your outreach performance and follow-ups.</p>
        </div>
        <div style={{ display: 'flex', gap: '12px' }}>
          {!hasSmtp && (
            <div className="status-indicator" style={{ color: 'var(--danger)' }}>
              <AlertCircle size={14} /> SMTP Not Configured
            </div>
          )}
          <button className="btn btn-primary" onClick={() => setShowComposer(true)} disabled={!hasSmtp && !smtpOverride}>
            <Plus size={16} /> New Campaign
          </button>
        </div>
      </div>

      {showComposer && (
        <div className="card" style={{ marginBottom: '24px', border: '2px solid var(--primary)' }}>
          <div className="card-header">
            <div className="card-title">New Tracked Campaign</div>
            <button className="btn btn-ghost" onClick={() => setShowComposer(false)}>Cancel</button>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label>Subject</label>
              <input value={subject} onChange={e => setSubject(e.target.value)} />
            </div>
            <div className="form-group">
              <label>Follow-up Delay (Hours)</label>
              <input type="number" value={followupDelay} onChange={e => setFollowupDelay(e.target.value)} />
            </div>
          </div>

          <div className="grid-2">
            <div className="form-group">
              <label>Initial Email (HTML)</label>
              <textarea rows="6" value={htmlBody} onChange={e => setHtmlBody(e.target.value)} />
              <button className="btn btn-ghost btn-sm" style={{ marginTop: '8px' }} onClick={() => {
                const sampleLead = { name: 'John Doe', company: 'Acme Corp', position: 'CEO', email: 'john@acme.com', first_name: 'John' };
                let preview = htmlBody;
                Object.entries(sampleLead).forEach(([k, v]) => { preview = preview.replace(new RegExp(`\\{${k}\\}`, 'g'), v); });
                setEmailPreviewHtml(preview);
                setShowEmailPreview(true);
              }}>
                <Eye size={12} /> Preview
              </button>
            </div>
            <div className="form-group">
              <label>Follow-up Email (if no open)</label>
              <textarea rows="6" value={followupBody} onChange={e => setFollowupBody(e.target.value)} />
            </div>
          </div>

          <div className="card" style={{ background: '#f8fafc', boxShadow: 'none', border: '1px dashed var(--border)', marginBottom: '20px' }}>
            <div style={{ fontSize: '13px', fontWeight: 700, marginBottom: '8px' }}>Target Audience</div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>{selectedIds.length} leads selected from database</span>
              <button className="btn btn-secondary btn-sm" onClick={() => navigate('/database')}>Change Selection</button>
            </div>
          </div>

          <button className="btn btn-primary" onClick={sendCampaign} disabled={!selectedIds.length}>
            <Send size={14} /> Launch Campaign
          </button>
        </div>
      )}

      {/* Overview Stats */}
      <div className="grid-4">
        <div className="stat-card">
          <div className="stat-header">
            <div className="stat-icon" style={{ background: '#e0e7ff', color: 'var(--primary)' }}><Mail size={20} /></div>
          </div>
          <div className="stat-value">{campaigns.reduce((acc, c) => acc + (c.sent_count || c.sends || 0) + (c.followup_sent_count || c.followups || 0), 0)}</div>
          <div className="stat-label">Total Emails (incl. follow-ups)</div>
        </div>
        <div className="stat-card">
          <div className="stat-header">
            <div className="stat-icon" style={{ background: '#dcfce7', color: 'var(--success)' }}><MousePointerClick size={20} /></div>
          </div>
          <div className="stat-value">{campaigns.reduce((acc, c) => acc + (c.opened_count || c.opens || 0), 0)}</div>
          <div className="stat-label">Total Opens</div>
        </div>
        <div className="stat-card">
          <div className="stat-header">
            <div className="stat-icon" style={{ background: '#fef3c7', color: '#b45309' }}><ArrowRight size={20} /></div>
          </div>
          <div className="stat-value">{campaigns.reduce((acc, c) => acc + (c.followup_sent_count || c.followups || 0), 0)}</div>
          <div className="stat-label">Follow-ups Sent</div>
        </div>
        <div className="stat-card">
          <div className="stat-header">
            <div className="stat-icon" style={{ background: '#e0f2fe', color: '#0369a1' }}><BarChart3 size={20} /></div>
          </div>
          <div className="stat-value">{campaigns.length}</div>
          <div className="stat-label">Total Campaigns</div>
        </div>
      </div>

      {/* Campaign List */}
      <div className="card">
        <div className="card-header">
          <div className="card-title">All Campaigns</div>
        </div>
        {campaigns.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon"><Mail size={48} /></div>
            <p>No campaigns yet. Create your first campaign to start tracking.</p>
          </div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Campaign Name</th>
                  <th>Subject</th>
                  <th>Sent</th>
                  <th>Opens</th>
                  <th>Follow-ups</th>
                  <th>Open Rate</th>
                  <th>Created</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {campaigns.map(c => {
                  const sent = c.sent_count || c.sends || 0;
                  const followups = c.followup_sent_count || c.followups || 0;
                  const totalSent = sent + followups;
                  const opens = c.opened_count || c.opens || 0;
                  const rate = sent > 0 ? ((opens / sent) * 100).toFixed(1) : '0';
                  return (
                    <tr key={c.id} style={{ cursor: 'pointer' }} onClick={() => openCampaignDetail(c)}>
                      <td style={{ fontWeight: 700 }}>{c.name}</td>
                      <td style={{ maxWidth: '200px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{c.subject}</td>
                      <td>{totalSent} ({sent} + {followups})</td>
                      <td>{opens}</td>
                      <td>{followups}</td>
                      <td>
                        <span className={`badge ${parseFloat(rate) > 10 ? 'badge-success' : parseFloat(rate) > 0 ? 'badge-warning' : 'badge-danger'}`}>
                          {rate}%
                        </span>
                      </td>
                      <td style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{c.created_at ? new Date(c.created_at).toLocaleDateString() : '—'}</td>
                      <td>
                        <div style={{ display: 'flex', gap: '8px' }} onClick={e => e.stopPropagation()}>
                          <button className="btn btn-ghost btn-sm" onClick={() => renderEmailPreview(c)} title="Preview Email">
                            <Eye size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Recent Sends */}
      {sends.length > 0 && (
        <div className="card">
          <div className="card-header">
            <div className="card-title">Recent Email Sends</div>
            <span className="stat-label">{sends.length} total</span>
          </div>
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Campaign</th>
                  <th>Status</th>
                  <th>Sent At</th>
                </tr>
              </thead>
              <tbody>
                {sends.slice(0, 15).map(s => (
                  <tr key={s.id}>
                    <td style={{ fontWeight: 600 }}>{s.email}</td>
                    <td>{s.campaign_name}</td>
                    <td>
                      <span className={`badge ${s.status === 'sent' ? 'badge-success' : s.status === 'failed' ? 'badge-danger' : 'badge-warning'}`}>
                        {s.status}
                      </span>
                    </td>
                    <td style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{s.sent_at ? new Date(s.sent_at).toLocaleString() : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Email Preview Modal */}
      {showEmailPreview && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.5)', zIndex: 100,
          display: 'flex', alignItems: 'center', justifyContent: 'center'
        }} onClick={() => setShowEmailPreview(false)}>
          <div style={{
            background: '#fff', borderRadius: '16px', width: '640px', maxHeight: '85vh',
            boxShadow: '0 25px 50px -12px rgba(0,0,0,0.25)', display: 'flex', flexDirection: 'column'
          }} onClick={e => e.stopPropagation()}>
            <div style={{
              padding: '20px 24px', borderBottom: '1px solid var(--border)',
              display: 'flex', justifyContent: 'space-between', alignItems: 'center'
            }}>
              <div>
                <div style={{ fontWeight: 700, fontSize: '16px' }}>Email Preview</div>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                  Sample lead: John Doe @ Acme Corp
                </div>
              </div>
              <button className="btn btn-ghost btn-sm" onClick={() => setShowEmailPreview(false)}>
                <X size={16} />
              </button>
            </div>
            <div style={{ padding: '24px', overflow: 'auto', flex: 1 }}>
              <div style={{
                background: '#f8fafc', borderRadius: '8px', border: '1px solid var(--border)',
                padding: '24px', minHeight: '300px'
              }}>
                <div dangerouslySetInnerHTML={{ __html: emailPreviewHtml }} />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
