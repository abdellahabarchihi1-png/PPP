import React, { useState, useCallback } from 'react';
import { RadarChart, Radar, PolarGrid, PolarAngleAxis, ResponsiveContainer, Tooltip } from 'recharts';
import { useBiometric } from '../hooks/useBiometric';
import { Panel, Btn } from '../components/UI';

export default function BiometricPage() {
  const [sessionId]   = useState(() => `session-${Date.now()}`);
  const [score, setScore] = useState(null);
  const [history, setHistory] = useState([]);
  const [active, setActive]   = useState(true);

  const onScore = useCallback((data) => {
    setScore(data);
    setHistory(prev => [...prev.slice(-29), {
      time: new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      bot_score: +(data.bot_score * 100).toFixed(1),
      confidence: +(data.confidence * 100).toFixed(1),
    }]);
  }, []);

  useBiometric(active ? sessionId : null, onScore);

  const isBot = score?.is_bot_suspected;
  const botPct = ((score?.bot_score || 0) * 100).toFixed(1);
  const confPct = ((score?.confidence || 0) * 100).toFixed(0);

  const radarData = score?.signals ? [
    { subject: 'Frappe', value: score.signals.keystroke_too_regular ? 80 : 20 },
    { subject: 'Souris', value: score.signals.mouse_too_linear ? 80 : score.signals.mouse_speed_superhuman ? 90 : 15 },
    { subject: 'Clics',  value: score.signals.clicks_too_precise ? 85 : 20 },
    { subject: 'Scroll', value: score.signals.scroll_robotic ? 80 : 15 },
    { subject: 'Activité', value: score.signals.no_mouse_activity ? 100 : 10 },
  ] : [
    { subject: 'Frappe', value: 0 },
    { subject: 'Souris', value: 0 },
    { subject: 'Clics',  value: 0 },
    { subject: 'Scroll', value: 0 },
    { subject: 'Activité', value: 0 },
  ];

  return (
    <div style={{ padding: 24, animation: 'fadeIn 0.3s ease' }}>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 320px', gap: 16 }}>

        {/* Score principal */}
        <Panel title="SCORE BOT DETECTION">
          <div style={{ padding: '28px 20px', textAlign: 'center' }}>
            {/* Ring visuel */}
            <div style={{ position: 'relative', width: 150, height: 150, margin: '0 auto 20px' }}>
              <svg viewBox="0 0 120 120" style={{ transform: 'rotate(-90deg)', width: '100%', height: '100%' }}>
                <circle cx="60" cy="60" r="50" fill="none" stroke="var(--bg-hover)" strokeWidth="10" />
                <circle cx="60" cy="60" r="50" fill="none"
                  stroke={isBot ? 'var(--red)' : score ? 'var(--green)' : 'var(--border-soft)'}
                  strokeWidth="10"
                  strokeLinecap="round"
                  strokeDasharray={`${314 * (score?.bot_score || 0)} 314`}
                  style={{ transition: 'stroke-dasharray 0.6s ease, stroke 0.4s ease' }}
                />
              </svg>
              <div style={{
                position: 'absolute', inset: 0,
                display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
              }}>
                <div style={{
                  fontFamily: 'var(--font-display)', fontSize: '2rem', fontWeight: 700, lineHeight: 1,
                  color: isBot ? 'var(--red)' : score ? 'var(--green)' : 'var(--text-muted)',
                }}>
                  {botPct}%
                </div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)', marginTop: 4 }}>
                  BOT SCORE
                </div>
              </div>
            </div>

            <div style={{
              display: 'inline-flex', alignItems: 'center', gap: 8,
              padding: '6px 18px',
              background: isBot ? 'var(--red-dim)' : score ? 'var(--green-dim)' : 'var(--bg-elevated)',
              border: `1px solid ${isBot ? 'var(--red)44' : score ? 'var(--green)44' : 'var(--border-dim)'}`,
              borderRadius: 20,
              fontFamily: 'var(--font-display)', fontSize: '1rem', fontWeight: 700,
              letterSpacing: '0.12em',
              color: isBot ? 'var(--red)' : score ? 'var(--green)' : 'var(--text-muted)',
            }}>
              <span style={{
                width: 8, height: 8, borderRadius: '50%',
                background: isBot ? 'var(--red)' : score ? 'var(--green)' : 'var(--text-muted)',
                animation: score ? 'blink 1.5s infinite' : 'none',
              }} />
              {isBot ? 'BOT SUSPECTÉ' : score ? 'HUMAIN CONFIRMÉ' : 'EN ATTENTE…'}
            </div>

            <div style={{ marginTop: 16, display: 'flex', justifyContent: 'center', gap: 24 }}>
              {[
                ['CONFIANCE', confPct + '%'],
                ['ÉVÉNEMENTS', score?.events_analyzed || 0],
              ].map(([k, v]) => (
                <div key={k} style={{ textAlign: 'center' }}>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)', letterSpacing: '0.08em' }}>{k}</div>
                  <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.1rem', fontWeight: 700, color: 'var(--text-primary)', marginTop: 2 }}>{v}</div>
                </div>
              ))}
            </div>

            <div style={{ marginTop: 20 }}>
              <Btn
                variant={active ? 'danger' : 'success'}
                onClick={() => setActive(a => !a)}
                style={{ minWidth: 140 }}
              >
                {active ? '⏹ ARRÊTER' : '▶ DÉMARRER'}
              </Btn>
            </div>

            <div style={{ marginTop: 12, fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)' }}>
              SESSION: {sessionId.split('-')[1]}
            </div>
          </div>
        </Panel>

        {/* Radar signaux */}
        <Panel title="SIGNAUX COMPORTEMENTAUX">
          <div style={{ padding: '16px 8px' }}>
            <ResponsiveContainer width="100%" height={240}>
              <RadarChart data={radarData}>
                <PolarGrid stroke="var(--border-dim)" />
                <PolarAngleAxis dataKey="subject"
                  tick={{ fill: 'var(--text-muted)', fontSize: 11, fontFamily: 'var(--font-mono)' }}
                />
                <Radar name="Bot signals" dataKey="value" stroke={isBot ? 'var(--red)' : 'var(--cyan)'}
                  fill={isBot ? 'var(--red)' : 'var(--cyan)'} fillOpacity={0.2} strokeWidth={1.5}
                />
                <Tooltip
                  contentStyle={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-soft)', borderRadius: 4, fontFamily: 'var(--font-mono)', fontSize: 11 }}
                  formatter={v => [`${v}%`, 'Anomalie']}
                />
              </RadarChart>
            </ResponsiveContainer>

            {/* Signaux détectés */}
            <div style={{ marginTop: 8 }}>
              {score?.signals && Object.keys(score.signals).length > 0 ? (
                Object.entries(score.signals).map(([key, sig]) => (
                  <div key={key} style={{
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                    padding: '5px 10px', marginBottom: 4,
                    background: 'var(--red-dim)', border: '1px solid var(--red)22',
                    borderRadius: 3,
                  }}>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--red)' }}>
                      ⚠ {key.replace(/_/g, ' ').toUpperCase()}
                    </span>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>
                      w={sig.weight?.toFixed(2)}
                    </span>
                  </div>
                ))
              ) : (
                <div style={{ textAlign: 'center', fontFamily: 'var(--font-mono)', fontSize: '0.68rem', color: 'var(--text-muted)', padding: '12px 0' }}>
                  {score ? 'Aucune anomalie détectée' : 'Interagissez avec la page pour générer des données biométriques'}
                </div>
              )}
            </div>
          </div>
        </Panel>

        {/* Historique scores */}
        <Panel title="HISTORIQUE">
          <div style={{ maxHeight: 460, overflowY: 'auto' }}>
            {history.length === 0 && (
              <div style={{ padding: 20, textAlign: 'center', fontFamily: 'var(--font-mono)', fontSize: '0.68rem', color: 'var(--text-muted)' }}>
                En attente de données…
              </div>
            )}
            {[...history].reverse().map((h, i) => (
              <div key={i} style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                padding: '8px 14px', borderBottom: '1px solid var(--border-dim)',
              }}>
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>{h.time}</span>
                <div style={{ display: 'flex', gap: 12 }}>
                  <span style={{
                    fontFamily: 'var(--font-mono)', fontSize: '0.72rem',
                    color: h.bot_score >= 70 ? 'var(--red)' : h.bot_score >= 40 ? 'var(--amber)' : 'var(--green)',
                  }}>
                    {h.bot_score}%
                  </span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>
                    c={h.confidence}%
                  </span>
                </div>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      {/* Explainer */}
      <div style={{
        marginTop: 16, padding: '14px 18px',
        background: 'var(--bg-surface)', border: '1px solid var(--border-dim)',
        borderRadius: 'var(--radius-md)',
        display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 16,
      }}>
        {[
          { icon: '⌨', label: 'FRAPPE CLAVIER', desc: 'Analyse dwell time et flight time entre les touches' },
          { icon: '◉', label: 'MOUVEMENT SOURIS', desc: 'Détecte vitesse irréelle et trajectoires trop linéaires' },
          { icon: '◈', label: 'PRÉCISION CLICS', desc: 'Un bot clique exactement au même pixel' },
          { icon: '↕', label: 'PATTERN SCROLL', desc: 'Vélocité constante = signature robotique' },
        ].map(item => (
          <div key={item.label}>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--cyan)', letterSpacing: '0.08em', marginBottom: 4 }}>
              {item.icon} {item.label}
            </div>
            <div style={{ fontFamily: 'var(--font-body)', fontSize: '0.72rem', color: 'var(--text-muted)', lineHeight: 1.5 }}>
              {item.desc}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
