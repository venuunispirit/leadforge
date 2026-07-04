import React, { useEffect, useState, useMemo } from 'react';
import {
  BarChart3, Globe, Camera, Briefcase, TrendingUp, Target, Zap,
  ArrowUpRight, ArrowDownRight, Clock, Database, Search, Layers,
  Activity, PieChart as PieIcon, Hash, CalendarDays,
} from 'lucide-react';
import { api, moneyNumber } from '../utils/api';
import { useData } from '../context/DataContext';
import {
  AreaChart, Area, BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts';

const C = {
  indigo: '#6366f1', emerald: '#10b981', amber: '#f59e0b',
  violet: '#8b5cf6', rose: '#f43f5e', cyan: '#06b6d4', sky: '#0ea5e9',
  slate: '#64748b',
};
const PIE_COLORS = [C.indigo, C.violet, C.amber, C.emerald, C.rose, C.cyan];

function Tip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div style={{
      background: 'var(--card-bg)', border: '1px solid var(--border)',
      borderRadius: 10, padding: '10px 14px', boxShadow: '0 8px 24px rgba(0,0,0,0.12)', fontSize: 12,
    }}>
      <div style={{ fontWeight: 700, marginBottom: 4, color: 'var(--text-main)' }}>{label}</div>
      {payload.map((p, i) => (
        <div key={i} style={{ display: 'flex', justifyContent: 'space-between', gap: 16, color: 'var(--text-muted)' }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
            <span style={{ width: 7, height: 7, borderRadius: '50%', background: p.color }} />
            {p.name}
          </span>
          <span style={{ fontWeight: 700, color: 'var(--text-main)' }}>{moneyNumber(p.value)}</span>
        </div>
      ))}
    </div>
  );
}

const card = (content, chart = false) => (
  <div className={`chart-card${chart ? ' chart-visual' : ''}`} style={{ breakInside: 'avoid', marginBottom: 14 }}>{content}</div>
);

export default function Discovery() {
  const { leads } = useData();
  const [timeline, setTimeline] = useState([]);
  const [days, setDays] = useState(30);
  const [groups, setGroups] = useState([]);

  useEffect(() => {
    api(`/api/analytics/timeline?days=${days}`).then(d => setTimeline(d.timeline || [])).catch(() => {});
    api('/api/stats').then(d => setGroups(d.groups || [])).catch(() => {});
  }, [days]);

  const timelineData = useMemo(() => timeline.map(d => ({
    date: d.date ? d.date.slice(5) : '',
    LinkedIn: d.linkedin || 0,
    Instagram: d.instagram || 0,
    'Maps/Biz': d.maps || 0,
    total: (d.linkedin || 0) + (d.instagram || 0) + (d.maps || 0),
  })), [timeline]);

  const platformTotals = useMemo(() => {
    const acc = { linkedin: 0, instagram: 0, maps: 0 };
    timeline.forEach(d => { acc.linkedin += d.linkedin || 0; acc.instagram += d.instagram || 0; acc.maps += d.maps || 0; });
    return acc;
  }, [timeline]);

  const totalFound = platformTotals.linkedin + platformTotals.instagram + platformTotals.maps;
  const recentDays = timeline.slice(-7);
  const recentTotal = recentDays.reduce((a, d) => a + (d.linkedin || 0) + (d.instagram || 0) + (d.maps || 0), 0);
  const dailyAvg = timeline.length ? Math.round(totalFound / timeline.length) : 0;

  const dbTotal = leads.length;
  const dbLinkedIn = leads.filter(l => (l.source || 'linkedin') === 'linkedin').length;
  const dbInstagram = leads.filter(l => l.source === 'instagram').length;
  const dbBusiness = leads.filter(l => l.source === 'google_business').length;

  const sourcePie = [
    { name: 'LinkedIn', value: platformTotals.linkedin },
    { name: 'Instagram', value: platformTotals.instagram },
    { name: 'Maps/Biz', value: platformTotals.maps },
  ].filter(s => s.value > 0);

  const topQueries = useMemo(() => {
    return groups.map(g => ({
      query: g.search_query || '—',
      source: (g.platform || 'linkedin').replace('google_business', 'Biz'),
      total: Number(g.total) || 0,
      emails: Number(g.emails) || 0,
      verified: Number(g.verified) || 0,
    })).sort((a, b) => b.total - a.total).slice(0, 8);
  }, [groups]);

  const thisWeek = timeline.slice(-7).reduce((a, d) => a + (d.linkedin || 0) + (d.instagram || 0) + (d.maps || 0), 0);
  const lastWeek = timeline.slice(-14, -7).reduce((a, d) => a + (d.linkedin || 0) + (d.instagram || 0) + (d.maps || 0), 0);
  const wowChange = lastWeek ? Math.round(((thisWeek - lastWeek) / lastWeek) * 100) : 0;

  return (
    <div style={{ padding: '16px 20px' }}>
      {/* ── KPI Row ── */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 12, marginBottom: 14 }}>
        <KPI icon={Target} color={C.indigo} label="Total Scraped" value={moneyNumber(totalFound)} sub="all time" />
        <KPI icon={TrendingUp} color={C.emerald} label="This Week" value={moneyNumber(thisWeek)}
          badge={wowChange !== 0 ? `${wowChange > 0 ? '+' : ''}${wowChange}%` : null} badgeColor={wowChange >= 0 ? C.emerald : C.rose}
          sub="vs last week" />
        <KPI icon={Zap} color={C.violet} label="Daily Avg" value={moneyNumber(dailyAvg)} sub={`over ${timeline.length} days`} />
        <KPI icon={Database} color={C.sky} label="In Database" value={moneyNumber(dbTotal)} sub="leads stored" />
        <KPI icon={Search} color={C.amber} label="Queries" value={topQueries.length} sub="unique searches" />
      </div>

      {/* ── Masonry Grid ── */}
      <div style={{ columnCount: 3, columnGap: 14 }}>

        {/* ── Timeline (tall) ── */}
        {card(
          <>
            <div className="chart-card-header">
              <div className="chart-card-title"><Activity size={15} color={C.indigo} /> Scraping Timeline</div>
              <div style={{ display: 'flex', gap: 4 }}>
                {[7, 30, 60, 90].map(d => (
                  <button key={d} className={`btn btn-sm ${days === d ? 'btn-primary' : 'btn-ghost'}`}
                    onClick={() => setDays(d)} style={{ fontSize: 10, padding: '2px 8px', borderRadius: 9999 }}>
                    {d}d
                  </button>
                ))}
              </div>
            </div>
            <div className="chart-card-body">
              <div style={{ height: 240 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={timelineData.length ? timelineData : [{ date: '', LinkedIn: 0 }]}>
                    <defs>
                      <linearGradient id="dLi" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={C.indigo} stopOpacity={0.25} /><stop offset="100%" stopColor={C.indigo} stopOpacity={0} /></linearGradient>
                      <linearGradient id="dIg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={C.violet} stopOpacity={0.25} /><stop offset="100%" stopColor={C.violet} stopOpacity={0} /></linearGradient>
                      <linearGradient id="dMp" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={C.amber} stopOpacity={0.25} /><stop offset="100%" stopColor={C.amber} stopOpacity={0} /></linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 9, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 9, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} width={28} />
                    <Tooltip content={<Tip />} />
                    <Area type="monotone" dataKey="LinkedIn" stroke={C.indigo} fill="url(#dLi)" strokeWidth={2} dot={false} activeDot={{ r: 4, fill: '#fff', strokeWidth: 2 }} />
                    <Area type="monotone" dataKey="Instagram" stroke={C.violet} fill="url(#dIg)" strokeWidth={2} dot={false} activeDot={{ r: 4, fill: '#fff', strokeWidth: 2 }} />
                    <Area type="monotone" dataKey="Maps/Biz" stroke={C.amber} fill="url(#dMp)" strokeWidth={2} dot={false} activeDot={{ r: 4, fill: '#fff', strokeWidth: 2 }} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <div style={{ display: 'flex', gap: 10, justifyContent: 'center', marginTop: 6 }}>
                <Pill color={C.indigo} label="LinkedIn" />
                <Pill color={C.violet} label="Instagram" />
                <Pill color={C.amber} label="Maps/Biz" />
              </div>
            </div>
          </>
        )}

        {/* ── Source Donut ── */}
        {card(
          <>
            <div className="chart-card-header">
              <div className="chart-card-title"><PieIcon size={15} color={C.violet} /> Source Split</div>
            </div>
            <div className="chart-card-body" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <div style={{ position: 'relative', height: 130, width: '100%' }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={sourcePie.length ? sourcePie : [{ name: '', value: 1 }]}
                      cx="50%" cy="50%" innerRadius={32} outerRadius={52} paddingAngle={3} dataKey="value" strokeWidth={0}>
                      {(sourcePie.length ? sourcePie : [{ name: '', value: 1 }]).map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                    </Pie>
                    <Tooltip content={<Tip />} />
                  </PieChart>
                </ResponsiveContainer>
                <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%, -50%)', textAlign: 'center' }}>
                  <div style={{ fontSize: 16, fontWeight: 800 }}>{moneyNumber(totalFound)}</div>
                  <div style={{ fontSize: 8, color: 'var(--text-muted)' }}>SCRAPED</div>
                </div>
              </div>
              {sourcePie.map((s, i) => (
                <div key={s.name} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', padding: '4px 0', fontSize: 11, borderTop: '1px solid var(--border)' }}>
                  <span style={{ display: 'flex', alignItems: 'center', gap: 5, color: 'var(--text-muted)' }}>
                    <span style={{ width: 7, height: 7, borderRadius: 2, background: PIE_COLORS[i] }} />{s.name}
                  </span>
                  <span style={{ fontWeight: 700 }}>{moneyNumber(s.value)}</span>
                </div>
              ))}
            </div>
          </>
        )}

        {/* ── DB Platform Bars ── */}
        {card(
          <>
            <div className="chart-card-header">
              <div className="chart-card-title"><Layers size={15} color={C.emerald} /> DB by Platform</div>
            </div>
            <div className="chart-card-body">
              <div style={{ height: 150 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={[
                    { name: 'LinkedIn', value: dbLinkedIn, color: C.indigo },
                    { name: 'Instagram', value: dbInstagram, color: C.violet },
                    { name: 'Business', value: dbBusiness, color: C.emerald },
                  ]} layout="vertical" margin={{ left: 10, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
                    <XAxis type="number" tick={{ fontSize: 9, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 11, fill: 'var(--text-muted)', fontWeight: 600 }} axisLine={false} tickLine={false} width={70} />
                    <Tooltip content={<Tip />} />
                    <Bar dataKey="value" radius={[0, 6, 6, 0]} barSize={20}>
                      {[C.indigo, C.violet, C.emerald].map((c, i) => <Cell key={i} fill={c} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </>
        )}

        {/* ── 7-Day Daily Trend ── */}
        {card(
          <>
            <div className="chart-card-header">
              <div className="chart-card-title"><CalendarDays size={15} color={C.cyan} /> Last 7 Days</div>
            </div>
            <div className="chart-card-body">
              <div style={{ height: 150 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={timeline.slice(-7).map(d => ({ date: d.date ? d.date.slice(5) : '', total: (d.linkedin || 0) + (d.instagram || 0) + (d.maps || 0) }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 9, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 9, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} width={28} />
                    <Tooltip content={<Tip />} />
                    <Bar dataKey="total" fill={C.cyan} radius={[4, 4, 0, 0]} barSize={20} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </>
        )}

        {/* ── Top Queries Table (spans full width inside column) ── */}
        {topQueries.length > 0 && card(
          <>
            <div className="chart-card-header">
              <div className="chart-card-title"><Hash size={15} color={C.amber} /> Top Queries</div>
              <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>by lead count</span>
            </div>
            <div style={{ padding: '0 4px 4px' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: 'left', padding: '6px 10px', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>#</th>
                    <th style={{ textAlign: 'left', padding: '6px 10px', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Query</th>
                    <th style={{ textAlign: 'left', padding: '6px 10px', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Source</th>
                    <th style={{ textAlign: 'right', padding: '6px 10px', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Leads</th>
                    <th style={{ textAlign: 'right', padding: '6px 10px', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Emails</th>
                    <th style={{ textAlign: 'right', padding: '6px 10px', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Verified</th>
                  </tr>
                </thead>
                <tbody>
                  {topQueries.map((q, i) => {
                    const srcColor = q.source === 'linkedin' ? C.indigo : q.source === 'instagram' ? C.violet : C.emerald;
                    return (
                      <tr key={i} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td style={{ padding: '6px 10px', fontSize: 10, fontWeight: 700, color: 'var(--text-muted)' }}>{i + 1}</td>
                        <td style={{ padding: '6px 10px', fontSize: 11, fontWeight: 600, maxWidth: 160, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{q.query}</td>
                        <td style={{ padding: '6px 10px' }}>
                          <span style={{ fontSize: 9, fontWeight: 700, padding: '2px 5px', borderRadius: 4, background: `${srcColor}15`, color: srcColor }}>{q.source}</span>
                        </td>
                        <td style={{ padding: '6px 10px', fontSize: 11, fontWeight: 700, textAlign: 'right' }}>{moneyNumber(q.total)}</td>
                        <td style={{ padding: '6px 10px', fontSize: 11, fontWeight: 600, textAlign: 'right', color: q.emails ? C.sky : 'var(--text-muted)' }}>{moneyNumber(q.emails)}</td>
                        <td style={{ padding: '6px 10px', fontSize: 11, fontWeight: 600, textAlign: 'right', color: q.verified ? C.emerald : 'var(--text-muted)' }}>{moneyNumber(q.verified)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}

        {/* ── Week Stats ── */}
        {card(
          <>
            <div className="chart-card-header">
              <div className="chart-card-title"><Clock size={15} color={C.rose} /> Weekly Stats</div>
            </div>
            <div className="chart-card-body" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <StatBox label="This Week" value={moneyNumber(thisWeek)} color={C.emerald} />
              <StatBox label="Last Week" value={moneyNumber(lastWeek)} color={C.slate} />
              <StatBox label="Change" value={`${wowChange > 0 ? '+' : ''}${wowChange}%`} color={wowChange >= 0 ? C.emerald : C.rose} />
              <StatBox label="7d Avg/Day" value={moneyNumber(recentDays.length ? Math.round(thisWeek / Math.max(recentDays.length, 1)) : 0)} color={C.sky} />
            </div>
          </>
        )}

        {/* ── Platform Totals ── */}
        {card(
          <>
            <div className="chart-card-header">
              <div className="chart-card-title"><Globe size={15} color={C.indigo} /> Scraped Totals</div>
            </div>
            <div className="chart-card-body" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <PStat icon={Briefcase} label="LinkedIn" value={platformTotals.linkedin} color={C.indigo} total={totalFound} />
              <PStat icon={Camera} label="Instagram" value={platformTotals.instagram} color={C.violet} total={totalFound} />
              <PStat icon={Globe} label="Maps/Biz" value={platformTotals.maps} color={C.amber} total={totalFound} />
            </div>
          </>
        )}

      </div>
    </div>
  );
}

function KPI({ icon: Icon, color, label, value, sub, badge, badgeColor }) {
  return (
    <div style={{
      background: 'var(--card-bg)', border: '1px solid var(--border)', borderRadius: 12,
      padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 5,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
        <div style={{ width: 28, height: 28, borderRadius: 7, background: `${color}12`, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Icon size={14} color={color} />
        </div>
        {badge && <span style={{ fontSize: 9, fontWeight: 700, padding: '2px 5px', borderRadius: 9999, background: `${badgeColor}15`, color: badgeColor }}>{badge}</span>}
      </div>
      <div style={{ fontSize: 18, fontWeight: 800, lineHeight: 1 }}>{value}</div>
      <div style={{ fontSize: 9, fontWeight: 600, color: 'var(--text-muted)' }}>{label}</div>
      {sub && <div style={{ fontSize: 8, color: 'var(--text-muted)' }}>{sub}</div>}
    </div>
  );
}

function Pill({ color, label }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 7px', borderRadius: 9999, fontSize: 9, fontWeight: 600, background: 'var(--content-bg)', color: 'var(--text-muted)' }}>
      <span style={{ width: 5, height: 5, borderRadius: '50%', background: color }} />{label}
    </span>
  );
}

function StatBox({ label, value, color }) {
  return (
    <div style={{ background: `${color}08`, borderRadius: 8, padding: '8px 10px', border: `1px solid ${color}15` }}>
      <div style={{ fontSize: 9, fontWeight: 600, color: 'var(--text-muted)', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 14, fontWeight: 800, color }}>{value}</div>
    </div>
  );
}

function PStat({ icon: Icon, label, value, color, total }) {
  const pct = total ? Math.round(value / total * 100) : 0;
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <div style={{ width: 26, height: 26, borderRadius: 6, background: `${color}12`, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
        <Icon size={13} color={color} />
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10, marginBottom: 2 }}>
          <span style={{ fontWeight: 600 }}>{label}</span>
          <span style={{ fontWeight: 700, color }}>{moneyNumber(value)} <span style={{ fontWeight: 400, color: 'var(--text-muted)' }}>({pct}%)</span></span>
        </div>
        <div style={{ height: 3, background: 'var(--border)', borderRadius: 2, overflow: 'hidden' }}>
          <div style={{ height: '100%', width: `${pct}%`, background: color, borderRadius: 2 }} />
        </div>
      </div>
    </div>
  );
}
