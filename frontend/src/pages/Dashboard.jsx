import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users, ShieldCheck, Send, Eye, Search, Globe, Flame,
  Mail, MousePointerClick, AlertTriangle, Clock, CheckCircle2,
  ArrowRight, TrendingUp, Zap, BarChart3, Target,
  RefreshCw, XCircle, Database, Camera,
  MapPin, Briefcase, Activity, Layers, Settings, Building2,
  UserCheck, UserX, Hash, CalendarDays, TrendingDown,
} from 'lucide-react';
import { moneyNumber, api } from '../utils/api';
import { useData } from '../context/DataContext';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts';

const C = {
  indigo: '#6366f1', emerald: '#10b981', amber: '#f59e0b',
  violet: '#8b5cf6', rose: '#f43f5e', cyan: '#06b6d4', sky: '#0ea5e9',
  slate: '#64748b',
};
const PIE_COLORS = [C.indigo, C.violet, C.amber, C.emerald, C.rose, C.cyan, C.sky];

export default function Dashboard() {
  const { stats, campaigns, leads, jobs, logs, verifyState, smtp } = useData();
  const navigate = useNavigate();
  const [recentLogs, setRecentLogs] = useState([]);

  useEffect(() => {
    api('/api/logs?limit=30').then(d => setRecentLogs(d.logs || [])).catch(() => {});
  }, []);

  const totalLeads = stats.total_leads || 0;
  const verified = stats.verified_leads || 0;
  const contacted = stats.contacted || 0;
  const responses = stats.responses || 0;
  const sentCount = stats.sent_email_count || 0;
  const openedCount = stats.opened_email_count || 0;
  const companies = stats.unique_companies || 0;

  // ── Email Breakdown ──
  const emailBreakdown = useMemo(() => {
    const good = leads.filter(l => l.email && l.email_verified).length;
    const unverified = leads.filter(l => l.email && !l.email_verified && !l.email.includes('@unknown.com') && !l.email.includes('join.linkedin')).length;
    const bad = leads.filter(l => (l.email || '').includes('@unknown.com') || (l.email || '').includes('join.linkedin')).length;
    const noEmail = leads.filter(l => !l.email).length;
    return { good, unverified, bad, noEmail };
  }, [leads]);

  // ── Contact Breakdown ──
  const contactBreakdown = useMemo(() => {
    const responded = leads.filter(l => l.contacted && l.response).length;
    const noReply = leads.filter(l => l.contacted && !l.response).length;
    const ready = leads.filter(l => l.email_verified && !l.contacted).length;
    const notReady = leads.filter(l => !l.email_verified && l.email).length;
    return { responded, noReply, ready, notReady };
  }, [leads]);

  // ── Source Pie ──
  const sourcePieData = useMemo(() => {
    const m = {};
    leads.forEach(l => {
      const s = (l.source || 'linkedin').replace('google_business', 'Business');
      m[s] = (m[s] || 0) + 1;
    });
    return Object.entries(m).map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value);
  }, [leads]);

  // ── Top Companies ──
  const topCompanies = useMemo(() => {
    const m = {};
    leads.forEach(l => {
      const c = (l.company || '').trim();
      if (c && c.length > 1) {
        if (!m[c]) m[c] = 0;
        m[c]++;
      }
    });
    return Object.entries(m).map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count).slice(0, 8);
  }, [leads]);

  // ── Position Distribution ──
  const positionDist = useMemo(() => {
    const keywords = { 'CEO/Founder': ['CEO', 'Founder', 'Co-Founder', 'Chief Executive'], 'CTO/Engineering': ['CTO', 'Chief Technology', 'Engineer', 'Developer', 'Architect'], 'Marketing': ['CMO', 'Marketing', 'Brand', 'Growth'], 'Finance': ['CFO', 'Finance', 'Accounting', 'Chief Financial'], 'VP/Director': ['VP', 'Vice President', 'Director'], 'Manager': ['Manager', 'Lead', 'Head'] };
    const counts = {};
    Object.keys(keywords).forEach(k => counts[k] = 0);
    leads.forEach(l => {
      const pos = (l.position || '').toLowerCase();
      let matched = false;
      for (const [group, terms] of Object.entries(keywords)) {
        if (terms.some(t => pos.includes(t.toLowerCase()))) { counts[group]++; matched = true; break; }
      }
      if (!matched) counts['Other'] = (counts['Other'] || 0) + 1;
    });
    return Object.entries(counts).filter(([, v]) => v > 0).map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value);
  }, [leads]);

  // ── Lead Freshness ──
  const freshness = useMemo(() => {
    const now = Date.now();
    const day = 86400000;
    const today = leads.filter(l => (now - new Date(l.created_at).getTime()) < day).length;
    const week = leads.filter(l => { const age = now - new Date(l.created_at).getTime(); return age >= day && age < 7 * day; }).length;
    const month = leads.filter(l => { const age = now - new Date(l.created_at).getTime(); return age >= 7 * day && age < 30 * day; }).length;
    const old = leads.filter(l => (now - new Date(l.created_at).getTime()) >= 30 * day).length;
    return { today, week, month, old };
  }, [leads]);

  // ── Job Stats ──
  const jobStats = useMemo(() => ({
    completed: jobs.filter(j => j.status === 'completed').length,
    running: jobs.filter(j => j.status === 'running').length,
    failed: jobs.filter(j => j.status === 'failed').length,
  }), [jobs]);

  // ── Health Score ──
  const healthScore = totalLeads > 0 ? Math.round(((verified * 0.3) + (contacted * 0.3) + (responses * 0.4)) / totalLeads * 100) : 0;
  const healthColor = healthScore > 30 ? C.emerald : healthScore > 10 ? C.amber : C.rose;

  // ── Alerts ──
  const alerts = [];
  const badCount = emailBreakdown.bad + emailBreakdown.noEmail;
  if (badCount > 0) alerts.push({ icon: AlertTriangle, color: C.amber, text: `${badCount} leads need better emails`, route: '/database' });
  if (emailBreakdown.unverified > 0) alerts.push({ icon: ShieldCheck, color: C.sky, text: `${emailBreakdown.unverified} emails unverified`, route: '/verification' });
  if (contactBreakdown.ready > 0) alerts.push({ icon: Send, color: C.emerald, text: `${contactBreakdown.ready} ready to contact`, route: '/campaigns' });
  if (jobStats.running > 0) alerts.push({ icon: RefreshCw, color: C.violet, text: `${jobStats.running} job running`, route: '/logs' });
  if (!smtp?.host) alerts.push({ icon: Settings, color: C.rose, text: 'SMTP not configured', route: '/settings' });

  const recentJobs = useMemo(() => jobs.filter(j => j.status === 'completed').slice(0, 6), [jobs]);

  function jobType(id) {
    if (id.startsWith('job_')) return { label: 'LinkedIn', color: C.indigo, icon: Briefcase };
    if (id.startsWith('insta_')) return { label: 'Instagram', color: C.violet, icon: Camera };
    if (id.startsWith('biz_')) return { label: 'Business', color: C.emerald, icon: Globe };
    if (id.startsWith('maps_')) return { label: 'Maps', color: C.amber, icon: MapPin };
    return { label: 'Other', color: C.slate, icon: Zap };
  }

  function logIcon(level) {
    if (level === 'error') return <XCircle size={11} color={C.rose} />;
    if (level === 'warning') return <AlertTriangle size={11} color={C.amber} />;
    return <CheckCircle2 size={11} color={C.emerald} />;
  }

  // ── Masonry layout: 3 columns, auto height ──
  const card = (content, style = {}) => (
    <div className="chart-card" style={{ breakInside: 'avoid', marginBottom: 14, ...style }}>{content}</div>
  );

  return (
    <div style={{ padding: '16px 20px' }}>

      {/* ── Health + Alerts Row ── */}
      <div style={{ display: 'flex', gap: 10, marginBottom: 14, alignItems: 'stretch' }}>
        <div className="chart-card" style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 16px', minWidth: 150 }}>
          <div style={{ position: 'relative', width: 44, height: 44, flexShrink: 0 }}>
            <svg viewBox="0 0 44 44" style={{ transform: 'rotate(-90deg)' }}>
              <circle cx="22" cy="22" r="18" fill="none" stroke="var(--border)" strokeWidth="4.5" />
              <circle cx="22" cy="22" r="18" fill="none" stroke={healthColor} strokeWidth="4.5"
                strokeDasharray={`${healthScore * 1.13} 113`} strokeLinecap="round" />
            </svg>
            <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%, -50%)', fontSize: 11, fontWeight: 800, color: healthColor }}>{healthScore}</div>
          </div>
          <div><div style={{ fontSize: 12, fontWeight: 700 }}>Pipeline</div><div style={{ fontSize: 9, color: 'var(--text-muted)' }}>health</div></div>
        </div>
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          {alerts.map((a, i) => {
            const Icon = a.icon;
            return (
              <div key={i} onClick={() => navigate(a.route)} style={{
                display: 'flex', alignItems: 'center', gap: 5, padding: '5px 10px', borderRadius: 7,
                cursor: 'pointer', border: `1px solid ${a.color}25`, background: `${a.color}06`,
                fontSize: 11, transition: 'all 0.15s',
              }} onMouseEnter={e => e.currentTarget.style.boxShadow = `0 2px 6px ${a.color}15`}
                onMouseLeave={e => e.currentTarget.style.boxShadow = 'none'}>
                <Icon size={11} color={a.color} />
                <span style={{ fontWeight: 600 }}>{a.text}</span>
                <ArrowRight size={9} color={a.color} />
              </div>
            );
          })}
          {alerts.length === 0 && <span style={{ fontSize: 11, color: C.emerald, fontWeight: 600 }}><CheckCircle2 size={12} style={{ verticalAlign: -2 }} /> All clear</span>}
        </div>
      </div>

      {/* ── Masonry Grid (CSS columns) ── */}
      <div style={{ columnCount: 3, columnGap: 14 }}>

        {/* ── Lead Sources Pie ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><Layers size={14} color={C.indigo} /> Lead Sources</div></div>
            <div style={{ padding: '8px 16px 14px', display: 'flex', alignItems: 'center', gap: 16 }}>
              <div style={{ position: 'relative', width: 110, height: 110, flexShrink: 0 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={sourcePieData.length ? sourcePieData : [{ name: '', value: 1 }]}
                      cx="50%" cy="50%" innerRadius={28} outerRadius={48} paddingAngle={3} dataKey="value" strokeWidth={0}>
                      {(sourcePieData.length ? sourcePieData : [{ name: '', value: 1 }]).map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                    </Pie>
                    <Tooltip formatter={v => moneyNumber(v)} contentStyle={{ background: 'var(--card-bg)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
                <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%, -50%)', textAlign: 'center' }}>
                  <div style={{ fontSize: 15, fontWeight: 800 }}>{moneyNumber(totalLeads)}</div>
                  <div style={{ fontSize: 8, color: 'var(--text-muted)' }}>TOTAL</div>
                </div>
              </div>
              <div style={{ flex: 1 }}>
                {sourcePieData.map((s, i) => (
                  <div key={s.name} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '3px 0', fontSize: 11 }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 5, color: 'var(--text-muted)' }}>
                      <span style={{ width: 7, height: 7, borderRadius: 2, background: PIE_COLORS[i % PIE_COLORS.length] }} />{s.name}
                    </span>
                    <span style={{ fontWeight: 700 }}>{moneyNumber(s.value)}</span>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {/* ── Email Health ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><Mail size={14} color={C.emerald} /> Email Health</div></div>
            <div style={{ padding: '8px 16px 14px', display: 'flex', flexDirection: 'column', gap: 6 }}>
              <HBar label="Verified" value={emailBreakdown.good} total={totalLeads} color={C.emerald} />
              <HBar label="Unverified" value={emailBreakdown.unverified} total={totalLeads} color={C.amber} />
              <HBar label="Bad/Unknown" value={emailBreakdown.bad} total={totalLeads} color={C.rose} />
              <HBar label="No Email" value={emailBreakdown.noEmail} total={totalLeads} color={C.slate} />
            </div>
          </>
        )}

        {/* ── Outreach Status ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><Send size={14} color={C.sky} /> Outreach</div></div>
            <div style={{ padding: '8px 16px 14px', display: 'flex', flexDirection: 'column', gap: 6 }}>
              <HBar label="Responded" value={contactBreakdown.responded} total={totalLeads} color={C.emerald} />
              <HBar label="No Reply" value={contactBreakdown.noReply} total={totalLeads} color={C.amber} />
              <HBar label="Ready to Send" value={contactBreakdown.ready} total={totalLeads} color={C.sky} />
              <HBar label="Not Ready" value={contactBreakdown.notReady} total={totalLeads} color={C.slate} />
            </div>
          </>
        )}

        {/* ── Top Companies ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><Building2 size={14} color={C.violet} /> Top Companies</div></div>
            <div style={{ padding: '6px 16px 14px' }}>
              {topCompanies.map((c, i) => (
                <div key={c.name} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 0' }}>
                  <span style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', width: 14, textAlign: 'right' }}>{i + 1}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 2 }}>
                      <span style={{ fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{c.name}</span>
                      <span style={{ fontWeight: 700, color: C.violet, marginLeft: 6, flexShrink: 0 }}>{c.count}</span>
                    </div>
                    <div style={{ height: 3, background: 'var(--border)', borderRadius: 2, overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${topCompanies[0].count ? (c.count / topCompanies[0].count * 100) : 0}%`, background: C.violet, borderRadius: 2 }} />
                    </div>
                  </div>
                </div>
              ))}
              {topCompanies.length === 0 && <div style={{ fontSize: 11, color: 'var(--text-muted)', textAlign: 'center', padding: 12 }}>No company data</div>}
            </div>
          </>
        )}

        {/* ── Position Distribution ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><UserCheck size={14} color={C.amber} /> Positions</div></div>
            <div style={{ padding: '6px 16px 14px' }}>
              {positionDist.map((p, i) => (
                <div key={p.name} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 0' }}>
                  <span style={{ fontSize: 10, width: 14, textAlign: 'right', fontWeight: 700, color: 'var(--text-muted)' }}>{i + 1}</span>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 2 }}>
                      <span style={{ fontWeight: 600 }}>{p.name}</span>
                      <span style={{ fontWeight: 700, color: C.amber }}>{p.value}</span>
                    </div>
                    <div style={{ height: 3, background: 'var(--border)', borderRadius: 2, overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${positionDist[0].value ? (p.value / positionDist[0].value * 100) : 0}%`, background: C.amber, borderRadius: 2 }} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {/* ── Lead Freshness ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><CalendarDays size={14} color={C.cyan} /> Lead Freshness</div></div>
            <div style={{ padding: '10px 16px 14px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <FreshStat label="Today" value={freshness.today} color={C.emerald} icon={TrendingUp} />
              <FreshStat label="This Week" value={freshness.week} color={C.sky} icon={ArrowRight} />
              <FreshStat label="This Month" value={freshness.month} color={C.amber} icon={Clock} />
              <FreshStat label="Older" value={freshness.old} color={C.slate} icon={TrendingDown} />
            </div>
          </>
        )}

        {/* ── Jobs Overview ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><Zap size={14} color={C.amber} /> Jobs</div></div>
            <div style={{ padding: '10px 16px 14px', display: 'flex', flexDirection: 'column', gap: 6 }}>
              <JobLine icon={CheckCircle2} label="Completed" value={jobStats.completed} color={C.emerald} />
              <JobLine icon={RefreshCw} label="Running" value={jobStats.running} color={C.violet} />
              <JobLine icon={XCircle} label="Failed" value={jobStats.failed} color={C.rose} />
            </div>
          </>
        )}

        {/* ── Verification Worker ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div className="chart-card-title"><ShieldCheck size={14} color={C.emerald} /> Verification</div>
              <span style={{
                fontSize: 9, fontWeight: 700, padding: '2px 7px', borderRadius: 9999,
                background: verifyState?.status === 'running' ? `${C.emerald}20` : 'var(--border)',
                color: verifyState?.status === 'running' ? C.emerald : 'var(--text-muted)',
              }}>{verifyState?.status || 'idle'}</span>
            </div>
            <div style={{ padding: '8px 16px 14px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '4px 12px' }}>
              <VStat label="Processed" value={verifyState?.processed || 0} color="var(--text-main)" />
              <VStat label="Valid" value={verifyState?.verified || 0} color={C.emerald} />
              <VStat label="Invalid" value={verifyState?.failed || 0} color={C.rose} />
              <VStat label="Queue" value={verifyState?.remaining_after_checkpoint || 0} color={C.amber} />
            </div>
            {verifyState?.status === 'running' && (
              <div style={{ padding: '0 16px 12px' }}>
                <div style={{ height: 4, background: 'var(--border)', borderRadius: 2, overflow: 'hidden' }}>
                  <div style={{ height: '100%', borderRadius: 2, background: `linear-gradient(90deg, ${C.emerald}, ${C.cyan})`,
                    width: `${verifyState?.processed ? (verifyState.processed / (verifyState.processed + (verifyState.remaining_after_checkpoint || 1)) * 100) : 0}%` }} />
                </div>
              </div>
            )}
          </>
        )}

        {/* ── SMTP Status ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0' }}><div className="chart-card-title"><Settings size={14} color={C.slate} /> SMTP</div></div>
            <div style={{ padding: '10px 16px 14px' }}>
              {smtp?.host ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
                    <span style={{ color: 'var(--text-muted)' }}>Host</span>
                    <span style={{ fontWeight: 600 }}>{smtp.host}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
                    <span style={{ color: 'var(--text-muted)' }}>From</span>
                    <span style={{ fontWeight: 600 }}>{smtp.from_email || '—'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
                    <span style={{ color: 'var(--text-muted)' }}>Port</span>
                    <span style={{ fontWeight: 600 }}>{smtp.port || 587}</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginTop: 4 }}>
                    <div style={{ width: 6, height: 6, borderRadius: '50%', background: C.emerald }} />
                    <span style={{ fontSize: 10, fontWeight: 600, color: C.emerald }}>Configured</span>
                  </div>
                </div>
              ) : (
                <div style={{ textAlign: 'center', padding: '8px 0' }}>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 6 }}>Not configured</div>
                  <button className="btn btn-sm btn-primary" onClick={() => navigate('/settings')} style={{ fontSize: 10 }}>Set Up →</button>
                </div>
              )}
            </div>
          </>
        )}

        {/* ── Recent Jobs (wide) ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div className="chart-card-title"><Clock size={14} color={C.cyan} /> Recent Jobs</div>
              <button className="btn btn-ghost btn-sm" onClick={() => navigate('/logs')} style={{ fontSize: 10 }}>All</button>
            </div>
            <div style={{ padding: '4px 8px 10px' }}>
              {recentJobs.length > 0 ? recentJobs.map((j, i) => {
                const t = jobType(j.job_id);
                const Icon = t.icon;
                return (
                  <div key={j.job_id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 10px', borderBottom: i < recentJobs.length - 1 ? '1px solid var(--border)' : 'none' }}>
                    <div style={{ width: 24, height: 24, borderRadius: 5, background: `${t.color}12`, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                      <Icon size={12} color={t.color} />
                    </div>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 11, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{j.progress || j.job_id}</div>
                      <div style={{ fontSize: 9, color: 'var(--text-muted)' }}>{j.completed_at ? new Date(j.completed_at).toLocaleDateString() : ''}</div>
                    </div>
                    <span style={{ fontSize: 10, fontWeight: 700, color: t.color }}>{j.results ? (j.results.total || j.results.total_leads || j.results.saved || 0) : '—'}</span>
                  </div>
                );
              }) : <div style={{ padding: 16, textAlign: 'center', color: 'var(--text-muted)', fontSize: 11 }}>No completed jobs</div>}
            </div>
          </>
        )}

        {/* ── Live Activity (wide) ── */}
        {card(
          <>
            <div style={{ padding: '14px 16px 0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div className="chart-card-title"><Activity size={14} color={C.rose} /> Live Activity</div>
              <span style={{ fontSize: 9, color: 'var(--text-muted)' }}>last 15</span>
            </div>
            <div style={{ maxHeight: 200, overflowY: 'auto', padding: '4px 8px 10px' }}>
              {recentLogs.slice(0, 15).map((log, i) => (
                <div key={i} style={{ display: 'flex', gap: 7, padding: '5px 10px', borderBottom: i < 14 ? '1px solid var(--border)' : 'none' }}>
                  <div style={{ marginTop: 1, flexShrink: 0 }}>{logIcon(log.level)}</div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 11, lineHeight: 1.3 }}>{log.message}</div>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)' }}>{new Date(log.created_at || log.ts).toLocaleTimeString()}</div>
                  </div>
                </div>
              ))}
              {recentLogs.length === 0 && <div style={{ padding: 16, textAlign: 'center', color: 'var(--text-muted)', fontSize: 11 }}>No activity</div>}
            </div>
          </>
        )}

      </div>

      {/* ── Quick Actions ── */}
      <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
        {[
          { icon: Search, label: 'LinkedIn', color: C.indigo, route: '/linkedin' },
          { icon: Globe, label: 'Business', color: C.emerald, route: '/business' },
          { icon: Camera, label: 'Instagram', color: C.violet, route: '/instagram' },
          { icon: MapPin, label: 'Maps', color: C.amber, route: '/maps' },
          { icon: ShieldCheck, label: 'Verify', color: C.sky, route: '/verification' },
          { icon: Send, label: 'Campaign', color: C.rose, route: '/campaigns' },
          { icon: Database, label: 'Database', color: C.slate, route: '/database' },
        ].map(a => (
          <div key={a.route} onClick={() => navigate(a.route)} style={{
            flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
            padding: '8px', borderRadius: 8, cursor: 'pointer', background: 'var(--card-bg)',
            border: '1px solid var(--border)', transition: 'all 0.15s', fontSize: 11, fontWeight: 600,
          }}
          onMouseEnter={e => { e.currentTarget.style.borderColor = a.color; e.currentTarget.style.boxShadow = `0 2px 6px ${a.color}12`; }}
          onMouseLeave={e => { e.currentTarget.style.borderColor = 'var(--border)'; e.currentTarget.style.boxShadow = 'none'; }}>
            <a.icon size={13} color={a.color} />{a.label}
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Sub Components ──
function HBar({ label, value, total, color }) {
  const pct = total ? Math.round(value / total * 100) : 0;
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 2 }}>
        <span style={{ fontWeight: 600 }}>{label}</span>
        <span style={{ fontWeight: 700, color }}>{moneyNumber(value)} <span style={{ fontWeight: 400, color: 'var(--text-muted)' }}>({pct}%)</span></span>
      </div>
      <div style={{ height: 4, background: 'var(--border)', borderRadius: 2, overflow: 'hidden' }}>
        <div style={{ height: '100%', width: `${pct}%`, background: color, borderRadius: 2, transition: 'width 0.4s' }} />
      </div>
    </div>
  );
}

function FreshStat({ label, value, color, icon: Icon }) {
  return (
    <div style={{ background: `${color}08`, borderRadius: 8, padding: '8px 10px', border: `1px solid ${color}15` }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 4 }}>
        <Icon size={11} color={color} />
        <span style={{ fontSize: 9, fontWeight: 600, color: 'var(--text-muted)' }}>{label}</span>
      </div>
      <div style={{ fontSize: 16, fontWeight: 800, color }}>{moneyNumber(value)}</div>
    </div>
  );
}

function JobLine({ icon: Icon, label, value, color }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
      <Icon size={12} color={color} />
      <span style={{ flex: 1, fontSize: 11, color: 'var(--text-muted)' }}>{label}</span>
      <span style={{ fontSize: 13, fontWeight: 800, color }}>{value}</span>
    </div>
  );
}

function VStat({ label, value, color }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
      <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{label}</span>
      <span style={{ fontSize: 13, fontWeight: 800, color }}>{moneyNumber(value)}</span>
    </div>
  );
}
