import React from 'react';

export default function Logs({ logs }) {
  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>System Logs</h1>
          <p>Real-time events from the Flask backend.</p>
        </div>
      </div>
      <div className="card" style={{ background: '#1e293b', color: '#fff' }}>
        <div style={{ maxHeight: 'calc(100vh - 250px)', overflowY: 'auto', fontFamily: 'monospace', fontSize: '12px' }}>
          {logs.map((l, i) => (
            <div key={i} style={{ padding: '4px 0', borderBottom: '1px solid #334155' }}>
              <span style={{ color: '#94a3b8' }}>[{new Date(l.created_at || l.ts).toLocaleTimeString()}]</span> 
              <span style={{ color: l.level === 'error' ? '#ef4444' : '#10b981', marginLeft: '8px' }}>{l.level}</span>: {l.message}
            </div>
          ))}
          {!logs.length && <div style={{ padding: '32px', textAlign: 'center', color: '#64748b' }}>No logs available</div>}
        </div>
      </div>
    </div>
  );
}
