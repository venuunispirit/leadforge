import React, { useState } from 'react';
import { Play, StopCircle, RefreshCw } from 'lucide-react';
import { api, moneyNumber } from '../utils/api';

export default function Verification({ verifyState, onJob }) {
  const [batchSize, setBatchSize] = useState(100);
  const [busy, setBusy] = useState(false);

  async function startWorker() {
    setBusy(true);
    try {
      await api('/api/verify-leads-background', { method: 'POST', body: JSON.stringify({ batch_size: batchSize }) });
    } catch (e) {
      alert(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function stopWorker() {
    await api('/api/verify-leads-background/stop', { method: 'POST' });
  }

  async function resetCheckpoint() {
    if (confirm('Reset checkpoint to ID 0?')) {
      await api('/api/verify-checkpoint/reset', { method: 'POST' });
    }
  }

  const progress = verifyState ? (verifyState.processed / (verifyState.processed + (verifyState.remaining_after_checkpoint || 0))) * 100 : 0;

  return (
    <div className="main-content">
      <div className="page-header">
        <div>
          <h1>Email Verification</h1>
          <p>Background worker processes unverified leads starting from last checkpoint.</p>
        </div>
      </div>

      <div className="verify-stats">
        <div className="stat-card">
          <div className="stat-value">{moneyNumber(verifyState?.processed)}</div>
          <div className="stat-label">Processed Today</div>
        </div>
        <div className="stat-card">
          <div className="stat-value" style={{ color: 'var(--success)' }}>{moneyNumber(verifyState?.verified)}</div>
          <div className="stat-label">Valid Emails</div>
        </div>
        <div className="stat-card">
          <div className="stat-value" style={{ color: 'var(--danger)' }}>{moneyNumber(verifyState?.failed)}</div>
          <div className="stat-label">Invalid Emails</div>
        </div>
        <div className="stat-card">
          <div className="stat-value">{moneyNumber(verifyState?.remaining_after_checkpoint)}</div>
          <div className="stat-label">Remaining in Queue</div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div className="card-title">Worker Controls</div>
          <div className="status-indicator">
            <div className={`dot ${verifyState?.status === 'running' ? 'online' : ''}`}></div>
            Status: {verifyState?.status || 'idle'}
          </div>
        </div>

        <div className="form-row">
          <div className="form-group">
            <label>Current Checkpoint (Last Processed ID)</label>
            <div style={{ fontSize: '24px', fontWeight: 800 }}>{verifyState?.last_id || 0}</div>
          </div>
          <div className="form-group">
            <label>Batch Size</label>
            <input type="number" value={batchSize} onChange={e => setBatchSize(e.target.value)} />
          </div>
        </div>

        <div className="progress-container">
          <div className="progress-label">
            <span>Overall Progress</span>
            <span>{Math.round(progress || 0)}%</span>
          </div>
          <div className="progress-bar">
            <div className="progress-fill" style={{ width: `${progress}%` }}></div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '12px' }}>
          <button className="btn btn-primary" onClick={startWorker} disabled={verifyState?.status === 'running' || busy}>
            <Play size={14} /> Start Worker
          </button>
          <button className="btn btn-secondary" onClick={stopWorker} disabled={verifyState?.status !== 'running'}>
            <StopCircle size={14} /> Stop
          </button>
          <button className="btn btn-secondary" onClick={resetCheckpoint}>
            <RefreshCw size={14} /> Reset Checkpoint
          </button>
        </div>
      </div>
    </div>
  );
}
