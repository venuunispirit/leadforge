import React from 'react';
import { useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import Topbar from './Topbar';
import { AlertCircle } from 'lucide-react';

export default function Layout({ children, error }) {
  const { pathname } = useLocation();
  const isDashboard = pathname === '/';

  return (
    <div className="app-container">
      <Sidebar />
      <div className="main-wrapper">
        <main className="content-area">
          <Topbar />
          {error && (
            <div className="toast-container">
              <div className="toast">
                <AlertCircle /> {error}
              </div>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
