import React from 'react';

// ── RiskBadge ──────────────────────────────────────────────────────────────────
export function RiskBadge({ level, score }) {
  const cfg = {
    critical: { color: 'var(--red)',    bg: 'var(--red-dim)',    label: 'CRITICAL' },
    high:     { color: 'var(--orange)', bg: 'var(--orange-dim)', label: 'HIGH' },
    medium:   { color: 'var(--amber)',  bg: 'var(--amber-dim)',  label: 'MEDIUM' },
    low:      { color: 'var(--green)',  bg: 'var(--green-dim)',  label: 'LOW' },
  }[level] || { color: 'var(--text-secondary)', bg: 'transparent', label: level?.toUpperCase() };

  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 6,
      padding: '3px 10px', borderRadius: 3,
      background: cfg.bg, border: `1px solid ${cfg.color}33`,
      color: cfg.color, fontFamily: 'var(--font-mono)',
      fontSize: '0.72rem', fontWeight: 600, letterSpacing: '0.06em',
      whiteSpace: 'nowrap',
    }}>
      <span style={{
        width: 5, height: 5, borderRadius: '50%',
        background: cfg.color,
        boxShadow: level === 'critical' ? `0 0 6px ${cfg.color}` : 'none',
        animation: level === 'critical' ? 'blink 1s infinite' : 'none',
      }} />
      {cfg.label}
      {score !== undefined && (
        <span style={{ opacity: 0.7, marginLeft: 2 }}>
          {(score * 100).toFixed(0)}%
        </span>
      )}
    </span>
  );
}

// ── ScoreBar ──────────────────────────────────────────────────────────────────
export function ScoreBar({ score, height = 4 }) {
  const color = score >= 0.90 ? 'var(--red)'
    : score >= 0.75 ? 'var(--orange)'
    : score >= 0.40 ? 'var(--amber)'
    : 'var(--green)';
  return (
    <div style={{
      width: '100%', height, background: 'var(--bg-hover)',
      borderRadius: height / 2, overflow: 'hidden',
    }}>
      <div style={{
        width: `${score * 100}%`, height: '100%',
        background: color,
        boxShadow: `0 0 8px ${color}88`,
        borderRadius: height / 2,
        transition: 'width 0.6s ease',
      }} />
    </div>
  );
}

// ── StatCard ──────────────────────────────────────────────────────────────────
export function StatCard({ label, value, sub, accent, icon }) {
  return (
    <div style={{
      background: 'var(--bg-surface)', border: '1px solid var(--border-dim)',
      borderRadius: 'var(--radius-md)', padding: '18px 20px',
      display: 'flex', flexDirection: 'column', gap: 4,
      transition: 'border-color var(--transition)',
      position: 'relative', overflow: 'hidden',
    }}
      onMouseEnter={e => e.currentTarget.style.borderColor = 'var(--border-soft)'}
      onMouseLeave={e => e.currentTarget.style.borderColor = 'var(--border-dim)'}
    >
      {accent && (
        <div style={{
          position: 'absolute', top: 0, left: 0, right: 0, height: 2,
          background: accent,
        }} />
      )}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <span style={{ color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.08em' }}>
          {label}
        </span>
        {icon && <span style={{ fontSize: '1rem', opacity: 0.5 }}>{icon}</span>}
      </div>
      <div style={{
        fontFamily: 'var(--font-display)', fontSize: '1.8rem',
        fontWeight: 700, color: accent || 'var(--text-primary)',
        letterSpacing: '0.02em', lineHeight: 1,
      }}>
        {value}
      </div>
      {sub && (
        <div style={{ color: 'var(--text-muted)', fontSize: '0.72rem', fontFamily: 'var(--font-mono)' }}>
          {sub}
        </div>
      )}
    </div>
  );
}

// ── Panel ─────────────────────────────────────────────────────────────────────
export function Panel({ title, children, action, style = {} }) {
  return (
    <div style={{
      background: 'var(--bg-surface)',
      border: '1px solid var(--border-dim)',
      borderRadius: 'var(--radius-md)',
      overflow: 'hidden',
      ...style,
    }}>
      {title && (
        <div style={{
          padding: '12px 18px',
          borderBottom: '1px solid var(--border-dim)',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <span style={{
            fontFamily: 'var(--font-mono)', fontSize: '0.75rem',
            letterSpacing: '0.1em', color: 'var(--cyan)',
            textTransform: 'uppercase',
          }}>
            {title}
          </span>
          {action}
        </div>
      )}
      {children}
    </div>
  );
}

// ── Button ────────────────────────────────────────────────────────────────────
export function Btn({ children, onClick, variant = 'ghost', small, disabled, style = {} }) {
  const variants = {
    primary: {
      background: 'var(--cyan)', color: 'var(--bg-void)',
      border: '1px solid var(--cyan)',
    },
    danger: {
      background: 'var(--red-dim)', color: 'var(--red)',
      border: '1px solid var(--red)33',
    },
    ghost: {
      background: 'transparent', color: 'var(--text-secondary)',
      border: '1px solid var(--border-soft)',
    },
    success: {
      background: 'var(--green-dim)', color: 'var(--green)',
      border: '1px solid var(--green)33',
    },
  };
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      style={{
        ...variants[variant],
        padding: small ? '4px 12px' : '7px 16px',
        borderRadius: 'var(--radius-sm)',
        fontFamily: 'var(--font-mono)',
        fontSize: small ? '0.7rem' : '0.75rem',
        letterSpacing: '0.06em',
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.5 : 1,
        transition: 'all var(--transition)',
        ...style,
      }}
    >
      {children}
    </button>
  );
}

// ── StatusDot ─────────────────────────────────────────────────────────────────
export function StatusDot({ status }) {
  const colors = {
    validated: 'var(--green)',
    blocked:   'var(--red)',
    reviewing: 'var(--amber)',
    pending:   'var(--text-muted)',
  };
  const color = colors[status] || 'var(--text-muted)';
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 5,
      color: 'var(--text-secondary)', fontSize: '0.72rem',
      fontFamily: 'var(--font-mono)',
    }}>
      <span style={{
        width: 6, height: 6, borderRadius: '50%',
        background: color,
        boxShadow: status === 'blocked' ? `0 0 5px ${color}` : 'none',
      }} />
      {status?.toUpperCase()}
    </span>
  );
}

// ── Spinner ───────────────────────────────────────────────────────────────────
export function Spinner({ size = 20 }) {
  return (
    <div style={{
      width: size, height: size,
      border: `2px solid var(--border-soft)`,
      borderTopColor: 'var(--cyan)',
      borderRadius: '50%',
      animation: 'spin 0.7s linear infinite',
      display: 'inline-block',
    }} />
  );
}
