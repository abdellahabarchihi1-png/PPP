import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

export default function Login() {
  const [form, setForm]   = useState({ username: '', password: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { login }  = useAuth();
  const navigate   = useNavigate();

  const submit = async (e) => {
    e.preventDefault();
    setError(''); setLoading(true);
    try {
      await login(form.username, form.password);
      navigate('/');
    } catch {
      setError('AUTHENTIFICATION ÉCHOUÉE — Identifiants invalides');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      minHeight: '100vh', display: 'flex',
      alignItems: 'center', justifyContent: 'center',
      background: 'var(--bg-void)',
      position: 'relative', overflow: 'hidden',
    }}>
      {/* Grid background */}
      <div style={{
        position: 'absolute', inset: 0,
        backgroundImage: `
          linear-gradient(rgba(56,189,248,0.03) 1px, transparent 1px),
          linear-gradient(90deg, rgba(56,189,248,0.03) 1px, transparent 1px)
        `,
        backgroundSize: '40px 40px',
      }} />

      {/* Glow */}
      <div style={{
        position: 'absolute', top: '30%', left: '50%',
        transform: 'translate(-50%,-50%)',
        width: 400, height: 400,
        background: 'radial-gradient(circle, rgba(56,189,248,0.06) 0%, transparent 70%)',
        pointerEvents: 'none',
      }} />

      <div style={{
        position: 'relative', zIndex: 1,
        width: 360,
        animation: 'fadeIn 0.4s ease',
      }}>
        {/* Header */}
        <div style={{ textAlign: 'center', marginBottom: 32 }}>
          <div style={{
            fontFamily: 'var(--font-display)',
            fontSize: '2.2rem', fontWeight: 700,
            letterSpacing: '0.2em',
            color: 'var(--cyan)',
            textShadow: '0 0 30px var(--cyan-glow)',
            marginBottom: 4,
          }}>
            SENTINEL
          </div>
          <div style={{
            fontFamily: 'var(--font-mono)',
            fontSize: '0.68rem', color: 'var(--text-muted)',
            letterSpacing: '0.15em',
          }}>
            FRAUD · SOC · v2 · SECURE ACCESS
          </div>
        </div>

        {/* Form */}
        <div style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-soft)',
          borderRadius: 'var(--radius-md)',
          padding: 28,
        }}>
          <form onSubmit={submit}>
            <div style={{ marginBottom: 16 }}>
              <label style={{
                display: 'block', marginBottom: 6,
                fontFamily: 'var(--font-mono)', fontSize: '0.68rem',
                color: 'var(--text-muted)', letterSpacing: '0.1em',
              }}>
                IDENTIFIANT
              </label>
              <input
                type="text"
                value={form.username}
                onChange={e => setForm(f => ({ ...f, username: e.target.value }))}
                autoComplete="username"
                style={{
                  width: '100%', padding: '10px 12px',
                  background: 'var(--bg-elevated)',
                  border: '1px solid var(--border-soft)',
                  borderRadius: 'var(--radius-sm)',
                  color: 'var(--text-primary)',
                  fontFamily: 'var(--font-mono)', fontSize: '0.85rem',
                  outline: 'none', transition: 'border-color var(--transition)',
                }}
                onFocus={e => e.target.style.borderColor = 'var(--cyan)'}
                onBlur={e => e.target.style.borderColor = 'var(--border-soft)'}
              />
            </div>

            <div style={{ marginBottom: 20 }}>
              <label style={{
                display: 'block', marginBottom: 6,
                fontFamily: 'var(--font-mono)', fontSize: '0.68rem',
                color: 'var(--text-muted)', letterSpacing: '0.1em',
              }}>
                MOT DE PASSE
              </label>
              <input
                type="password"
                value={form.password}
                onChange={e => setForm(f => ({ ...f, password: e.target.value }))}
                autoComplete="current-password"
                style={{
                  width: '100%', padding: '10px 12px',
                  background: 'var(--bg-elevated)',
                  border: '1px solid var(--border-soft)',
                  borderRadius: 'var(--radius-sm)',
                  color: 'var(--text-primary)',
                  fontFamily: 'var(--font-mono)', fontSize: '0.85rem',
                  outline: 'none', transition: 'border-color var(--transition)',
                }}
                onFocus={e => e.target.style.borderColor = 'var(--cyan)'}
                onBlur={e => e.target.style.borderColor = 'var(--border-soft)'}
              />
            </div>

            {error && (
              <div style={{
                marginBottom: 16, padding: '8px 12px',
                background: 'var(--red-dim)', border: '1px solid var(--red)33',
                borderRadius: 'var(--radius-sm)',
                fontFamily: 'var(--font-mono)', fontSize: '0.68rem',
                color: 'var(--red)', letterSpacing: '0.04em',
              }}>
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !form.username || !form.password}
              style={{
                width: '100%', padding: '11px',
                background: loading ? 'var(--bg-elevated)' : 'var(--cyan)',
                color: loading ? 'var(--text-muted)' : 'var(--bg-void)',
                border: '1px solid var(--cyan)',
                borderRadius: 'var(--radius-sm)',
                fontFamily: 'var(--font-mono)',
                fontSize: '0.78rem', fontWeight: 700,
                letterSpacing: '0.15em',
                cursor: loading ? 'not-allowed' : 'pointer',
                transition: 'all var(--transition)',
              }}
            >
              {loading ? 'AUTHENTIFICATION...' : 'ACCÈS AUTORISÉ'}
            </button>
          </form>
        </div>

        <div style={{
          textAlign: 'center', marginTop: 16,
          fontFamily: 'var(--font-mono)', fontSize: '0.62rem',
          color: 'var(--text-muted)', letterSpacing: '0.06em',
        }}>
          ACCÈS RÉSERVÉ AUX ANALYSTES SOC AUTORISÉS
        </div>
      </div>
    </div>
  );
}
