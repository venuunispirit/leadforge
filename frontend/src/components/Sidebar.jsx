import React, { useState, useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Search,
  Database,
  ShieldCheck,
  Send,
  Settings,
  ListChecks,
  Briefcase,
  Camera,
  MapPin,
  Store,
  Palette,
  Link2,
} from 'lucide-react';

const menuItems = [
  { path: '/', label: 'Dashboard', icon: LayoutDashboard, group: 'General' },
  { path: '/discovery', label: 'Discovery Hub', icon: Search, group: 'Tools' },
  { path: '/linkedin', label: 'LinkedIn', icon: Briefcase, group: 'Scrapers' },
  { path: '/instagram', label: 'Instagram', icon: Camera, group: 'Scrapers' },
  { path: '/maps', label: 'Google Maps', icon: MapPin, group: 'Scrapers' },
  { path: '/business', label: 'Business', icon: Store, group: 'Scrapers' },
  { path: '/database', label: 'Lead Database', icon: Database, group: 'Tools' },
  { path: '/verification', label: 'Verification', icon: ShieldCheck, group: 'Tools' },
  { path: '/backlinks', label: 'Backlink Creator', icon: Link2, group: 'Tools' },
  { path: '/campaigns', label: 'Campaigns', icon: Send, group: 'Outreach' },
  { path: '/settings', label: 'Settings', icon: Settings, group: 'System' },
  { path: '/logs', label: 'System Logs', icon: ListChecks, group: 'System' },
];

const groups = [...new Set(menuItems.map(i => i.group))];

const themes = [
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
  { id: 'ocean', label: 'Ocean' },
  { id: 'forest', label: 'Forest' },
  { id: 'sunset', label: 'Sunset' },
];

export default function Sidebar() {
  const [theme, setTheme] = useState(() => localStorage.getItem('app-theme') || 'light');

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('app-theme', theme);
  }, [theme]);

  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <span>F</span> <b>LeadForge</b>
      </div>

      {groups.map(group => (
        <div key={group} className="nav-group">
          <div className="nav-label">{group}</div>
          {menuItems.filter(i => i.group === group).map(item => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === '/'}
                className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </div>
      ))}

      <div className="theme-slider-container">
        <div className="theme-slider-label">
          <Palette size={12} /> Theme
        </div>
        <div className="theme-slider-track">
          {themes.map(t => (
            <div
              key={t.id}
              className={`theme-dot ${theme === t.id ? 'active' : ''}`}
              data-theme={t.id}
              onClick={() => setTheme(t.id)}
              title={t.label}
            >
              {t.label.charAt(0)}
            </div>
          ))}
        </div>
      </div>
    </aside>
  );
}
