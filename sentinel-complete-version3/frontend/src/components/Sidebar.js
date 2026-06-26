import React from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

const NAV = [
  { path: '/',          icon: '⬡', label: 'OVERVIEW' },
  { path: '/feed',      icon: '◈', label: 'TX FEED' },
  { path: '/graph',     icon: '◉', label: 'FRAUD GRAPH' },
  { path: '/xai',       icon: '◎', label: 'XAI PANEL' },
  { path: '/kyc',       icon: '◆', label: 'KYC' },
  { path: '/biometric', icon: '◐', label: 'BIOMETRIC' },
];

export default function Sidebar({ biometricScore }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const isBotSuspect = biometricScore?.is_bot_suspected;

  return (
    <aside style={{
      width: 200, minHeight: '100vh',
      background: 'var(--bg-surface)',
      borderRight: '1px solid var(--border-dim)',
      display: 'flex', flexDirection: 'column',
      position: 'fixed', top: 0, left: 0, zIndex: 100,
    }}>
      {/* Logo */}
      <div style={{
        padding: '20px 16px 16px',
        borderBottom: '1px solid var(--border-dim)',
      }}>
        <div style={{
          fontFamily: 'var(--font-display)',
          fontSize: '1.2rem', fontWeight: 700,
          letterSpacing: '0.15em',
          color: 'var(--cyan)',
          textShadow: '0 0 20px var(--cyan-glow)',
        }}>
          SENTINEL
        </div>
        <div style={{
          fontFamily: 'var(--font-mono)',
          fontSize: '0.62rem', color: 'var(--text-muted)',
          letterSpacing: '0.12em', marginTop: 2,
        }}>
          FRAUD·SOC·v2
        </div>
      </div>

      {/* Nav */}
      <nav style={{ flex: 1, padding: '12px 0' }}>
        {NAV.map(item => {
          const active = location.pathname === item.path;
          return (
            <button
              key={item.path}
              onClick={() => navigate(item.path)}
              style={{
                display: 'flex', alignItems: 'center', gap: 10,
                width: '100%', padding: '10px 16px',
                background: active ? 'var(--cyan-dim)' : 'transparent',
                borderLeft: `2px solid ${active ? 'var(--cyan)' : 'transparent'}`,
                border: 'none',
                cursor: 'pointer',
                transition: 'all var(--transition)',
                color: active ? 'var(--cyan)' : 'var(--text-muted)',
              }}
              onMouseEnter={e => {
                if (!active) {
                  e.currentTarget.style.background = 'var(--bg-hover)';
                  e.currentTarget.style.color = 'var(--text-secondary)';
                }
              }}
              onMouseLeave={e => {
                if (!active) {
                  e.currentTarget.style.background = 'transparent';
                  e.currentTarget.style.color = 'var(--text-muted)';
                }
              }}
            >
              <span style={{ fontSize: '0.9rem', width: 16, textAlign: 'center' }}>
                {item.icon}
              </span>
              <span style={{
                fontFamily: 'var(--font-mono)',
                fontSize: '0.68rem', letterSpacing: '0.1em',
              }}>
                {item.label}
              </span>
            </button>
          );
        })}
      </nav>

      {/* Biometric status */}
      {biometricScore && (
        <div style={{
          margin: '0 12px 12px',
          padding: '10px 12px',
          background: isBotSuspect ? 'var(--red-dim)' : 'var(--bg-elevated)',
          border: `1px solid ${isBotSuspect ? 'var(--red)44' : 'var(--border-dim)'}`,
          borderRadius: 'var(--radius-sm)',
        }}>
          <div style={{
            fontFamily: 'var(--font-mono)', fontSize: '0.6rem',
            color: 'var(--text-muted)', letterSpacing: '0.08em', marginBottom: 6,
          }}>
            BIOMETRIC
          </div>
          <div style={{
            display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          }}>
            <span style={{
              fontFamily: 'var(--font-mono)', fontSize: '0.75rem',
              color: isBotSuspect ? 'var(--red)' : 'var(--green)',
            }}>
              {isBotSuspect ? '⚠ BOT' : '✓ HUMAN'}
            </span>
            <span style={{
              fontFamily: 'var(--font-mono)', fontSize: '0.7rem',
              color: 'var(--text-secondary)',
            }}>
              {((biometricScore.bot_score || 0) * 100).toFixed(0)}%
            </span>
          </div>
        </div>
      )}

      {/* User */}
      <div style={{
        padding: '12px 16px',
        borderTop: '1px solid var(--border-dim)',
      }}>
        <div style={{
          fontFamily: 'var(--font-mono)', fontSize: '0.68rem',
          color: 'var(--text-secondary)', marginBottom: 2,
        }}>
          {user?.username?.toUpperCase()}
        </div>
        <div style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <span style={{
            fontFamily: 'var(--font-mono)', fontSize: '0.6rem',
            color: 'var(--text-muted)', letterSpacing: '0.06em',
          }}>
            {user?.role?.toUpperCase()}
          </span>
          <button
            onClick={logout}
            style={{
              background: 'none', border: 'none', cursor: 'pointer',
              color: 'var(--text-muted)', fontSize: '0.65rem',
              fontFamily: 'var(--font-mono)',
              transition: 'color var(--transition)',
            }}
            onMouseEnter={e => e.currentTarget.style.color = 'var(--red)'}
            onMouseLeave={e => e.currentTarget.style.color = 'var(--text-muted)'}
          >
            EXIT
          </button>
        </div>
      </div>
    </aside>
  );
}
