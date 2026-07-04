import React, { useState } from 'react';
import { Mail, RefreshCw, MapPin } from 'lucide-react';
import { api } from '../utils/api';
import { useData } from '../context/DataContext';

export default function Settings() {
  const { smtp, setSmtp } = useData();
  const [googleMapsKey, setGoogleMapsKey] = useState(localStorage.getItem('google_maps_key') || '');
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    try {
      await api('/api/settings/smtp', { method: 'POST', body: JSON.stringify(smtp) });
      localStorage.setItem('google_maps_key', googleMapsKey);
      await api('/api/settings/maps-key', { method: 'POST', body: JSON.stringify({ key: googleMapsKey }) });
      alert('Settings saved!');
    } catch (e) {
      alert(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Settings</h1>
          <p>Configure your outreach infrastructure.</p>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div className="card-title"><Mail size={18} /> SMTP Configuration</div>
        </div>
        <div className="form-row">
          <div className="form-group"><label>SMTP Host</label><input value={smtp.host || ''} onChange={e => setSmtp({...smtp, host: e.target.value})} placeholder="smtp.gmail.com" /></div>
          <div className="form-group"><label>Port</label><input type="number" value={smtp.port || 587} onChange={e => setSmtp({...smtp, port: e.target.value})} /></div>
        </div>
        <div className="form-row">
          <div className="form-group"><label>Username</label><input value={smtp.username || ''} onChange={e => setSmtp({...smtp, username: e.target.value})} /></div>
          <div className="form-group"><label>Password</label><input type="password" value={smtp.password || ''} onChange={e => setSmtp({...smtp, password: e.target.value})} /></div>
        </div>
        <div className="form-row">
          <div className="form-group"><label>From Email</label><input value={smtp.from_email || ''} onChange={e => setSmtp({...smtp, from_email: e.target.value})} /></div>
          <div className="form-group"><label>From Name</label><input value={smtp.from_name || ''} onChange={e => setSmtp({...smtp, from_name: e.target.value})} /></div>
        </div>
        <div className="form-group">
          <label>Reply-To (Optional)</label>
          <input value={smtp.reply_to || ''} onChange={e => setSmtp({...smtp, reply_to: e.target.value})} />
        </div>
        <button className="btn btn-primary" onClick={save} disabled={busy}>
          <RefreshCw size={14} className={busy ? 'spin' : ''} /> {busy ? 'Saving...' : 'Save Configuration'}
        </button>
      </div>

      <div className="card" style={{ marginTop: '24px' }}>
        <div className="card-header">
          <div className="card-title"><MapPin size={18} color="#ea4335" /> Google Maps API</div>
        </div>
        <div className="form-group">
          <label>Google Maps API Key</label>
          <input value={googleMapsKey} onChange={e => setGoogleMapsKey(e.target.value)} placeholder="Paste your Google Places API key here" />
        </div>
        <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
          Required for Maps scraper. Get a key at <a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noopener noreferrer" style={{ color: 'var(--primary)' }}>Google Cloud Console</a> (enable Places API).
        </div>
      </div>
    </div>
  );
}
