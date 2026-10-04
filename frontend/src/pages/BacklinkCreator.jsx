import React, { useState } from 'react';
import { Link2, Play, Copy, ExternalLink } from 'lucide-react';
import { api } from '../utils/api';

export default function BacklinkCreator() {
  const [url, setUrl] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  async function analyze() {
    if (!url.trim()) return alert('Enter a URL');
    setBusy(true); setError(''); setResult(null);
    try {
      const res = await api('/api/backlink-creator', { method: 'POST', body: JSON.stringify({ url: url.trim() }) });
      setResult(res.analysis);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function copy(text) {
    navigator.clipboard.writeText(text);
    alert('Copied!');
  }

  const bl = result?.backlinks;

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Backlink Creator</h1>
          <p>Give a website URL — the engine studies the site in detail and writes backlink ideas for it.</p>
        </div>
      </div>

      <div className="card" style={{ padding: 20, marginBottom: 20 }}>
        <div style={{ display: 'flex', gap: 10 }}>
          <input style={{ flex: 1 }} type="text" placeholder="https://example.com" value={url} onChange={e => setUrl(e.target.value)} onKeyDown={e => e.key === 'Enter' && analyze()} />
          <button className="btn btn-primary" onClick={analyze} disabled={busy}>
            <Play size={14} /> {busy ? 'Analyzing...' : 'Analyze & Create Backlinks'}
          </button>
        </div>
        {error && <p style={{ color: 'crimson', marginTop: 10 }}>{error}</p>}
      </div>

      {result && (
        <>
          <div className="card" style={{ padding: 20, marginBottom: 20 }}>
            <h3><ExternalLink size={16} /> Site Analysis</h3>
            <p><b>Title:</b> {result.title || '—'}</p>
            <p><b>Meta description:</b> {result.meta_description || '—'}</p>
            <p><b>H1:</b> {result.h1.join(' | ') || '—'}</p>
            <p><b>Words:</b> {result.word_count} · <b>Images:</b> {result.images} · <b>Internal links:</b> {result.internal_links} · <b>External links:</b> {result.external_links}</p>
            <p><b>Top keywords:</b> {result.top_keywords.join(', ')}</p>
            {result.sample_text && <p style={{ color: '#666' }}>“{result.sample_text}…”</p>}
          </div>

          {result.existing_backlinks && (
            <div className="card" style={{ padding: 20, marginBottom: 20 }}>
              <h3>Existing Backlinks / Mentions Found ({result.existing_backlinks.count})</h3>
              <p style={{ color: '#888' }}>Source: {result.existing_backlinks.source}. Queries: {result.existing_backlinks.queries.join(' | ')}</p>
              {result.existing_backlinks.error && <p style={{ color: 'crimson' }}>{result.existing_backlinks.error}</p>}
              <ul>
                {(result.existing_backlinks.results || []).map((r, i) => (
                  <li key={i}><a href={r.url} target="_blank" rel="noreferrer">{r.title || r.url}</a><br /><small style={{ color: '#888' }}>{r.url} — via: {r.query}</small></li>
                ))}
              </ul>
            </div>
          )}

          <div className="card" style={{ padding: 20, marginBottom: 20 }}>
            <h3><Link2 size={16} /> Generated Backlinks</h3>
            <p><b>Anchor texts:</b> {bl.anchor_texts.join(' · ')}</p>
            <p><b>Guest post ideas:</b></p>
            <ul>{bl.guest_post_titles.map((t, i) => <li key={i}>{t}</li>)}</ul>
            <p><b>Directories to submit:</b></p>
            <ul>{bl.directories.map((d, i) => <li key={i}><b>{d.name}</b> — {d.note}</li>)}</ul>
            <p><b>Social profiles:</b> {bl.social_profiles.join(' · ')}</p>
            <p><b>Comment template:</b></p>
            <pre style={{ whiteSpace: 'pre-wrap' }}>{bl.forum_comment_template}</pre>
            <button className="btn" onClick={() => copy(bl.forum_comment_template)}><Copy size={14} /> Copy</button>
            <p><b>Outreach pitch:</b></p>
            <pre style={{ whiteSpace: 'pre-wrap' }}>{bl.outreach_pitch}</pre>
            <button className="btn" onClick={() => copy(bl.outreach_pitch)}><Copy size={14} /> Copy</button>
          </div>
        </>
      )}
    </div>
  );
}
