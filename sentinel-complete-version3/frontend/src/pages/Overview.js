import React, { useState, useEffect, useRef } from 'react';
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { transactionAPI } from '../services/api';
import { createTransactionWS } from '../services/api';
import { StatCard, Panel, RiskBadge, ScoreBar, Btn } from '../components/UI';
import { format } from 'date-fns';
import { toast } from 'react-toastify'; // Importation pour les Toasts In-App

const MAX_FEED = 60;

export default function Overview() {
  const [stats, setStats]   = useState(null);
  const [feed, setFeed]     = useState([]);
  const [history, setHistory] = useState([]);
  const wsRef = useRef(null);

  // 1. Demander la permission pour les notifications système (OS-level) au chargement
  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') {
      Notification.requestPermission();
    }
  }, []);

  // Charger stats initiales
  useEffect(() => {
    transactionAPI.stats().then(r => setStats(r.data)).catch(() => {});
    transactionAPI.list({ limit: 20 }).then(r => {
      const txs = r.data?.transactions || [];
      setFeed(txs);
      // Construire historique pour le graphe
      const grouped = {};
      txs.forEach(tx => {
        const key = format(new Date(tx.created_at), 'HH:mm');
        if (!grouped[key]) grouped[key] = { time: key, total: 0, fraud: 0 };
        grouped[key].total++;
        if (tx.risk_level === 'high' || tx.risk_level === 'critical') grouped[key].fraud++;
      });
      setHistory(Object.values(grouped).slice(-20));
    }).catch(() => {});
  }, []);

  // 2. WebSocket live feed + Déclencheur d'alertes immédiates
  useEffect(() => {
    const ws = createTransactionWS(tx => {
      // Insertion de la nouvelle transaction dans le flux
      setFeed(prev => [tx, ...prev].slice(0, MAX_FEED));
      
      // Mise à jour des compteurs globaux
      setStats(prev => prev ? {
        ...prev,
        total_transactions: (prev.total_transactions || 0) + 1,
        fraud_detected: tx.risk_level === 'critical' || tx.risk_level === 'high'
          ? (prev.fraud_detected || 0) + 1 : (prev.fraud_detected || 0),
      } : prev);

      // --- LOGIQUE D'ALERTE IMMÉDIATE (Amélioration 2) ---
      if (tx.risk_level === 'critical' || tx.risk_level === 'high') {
        const messageStr = `Compte: ${tx.source_account?.slice(0,8)}… ➜ ${tx.amount}€ (${Math.round(tx.fraud_score * 100)}%)`;
        
        // A. Toast Notification Graphique (Dans l'application)
        toast.error(`🚨 ALERTE ${tx.risk_level.toUpperCase()} : ${messageStr}`, {
          position: "top-right",
          autoClose: 6000,
          hideProgressBar: false,
          closeOnClick: true,
          pauseOnHover: true,
          draggable: true,
          progress: undefined,
        });

        // B. Notification Browser Native (Niveau OS - Visible même si l'onglet est masqué)
        if ('Notification' in window && Notification.permission === 'granted') {
          new Notification(`[SENTINEL SOC] Fraude Suspectée`, {
            body: `Une transaction critique de ${tx.amount}€ a été interceptée. Action requise.`,
            icon: '/favicon.ico' // Optionnel : chemin vers ton logo si dispo
          });
        }
      }
      // ----------------------------------------------------
    });

    wsRef.current = ws;
    return () => ws.close();
  }, []);

  const criticalCount = feed.filter(t => t.risk_level === 'critical').length;
  const highCount     = feed.filter(t => t.risk_level === 'high').length;

  return (
    <div style={{ padding: 24, animation: 'fadeIn 0.3s ease' }}>
      {/* KPI row */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 12, marginBottom: 20 }}>
        <StatCard
          label="TRANSACTIONS TOTAL"
          value={(stats?.total_transactions ?? feed.length).toLocaleString()}
          sub="depuis minuit"
          accent="var(--cyan)"
          icon="◈"
        />
        <StatCard
          label="FRAUDES DÉTECTÉES"
          value={stats?.fraud_detected ?? (highCount + criticalCount)}
          sub={`taux ${stats ? ((stats.fraud_detected/Math.max(1,stats.total_transactions))*100).toFixed(1) : '—'}%`}
          accent="var(--red)"
          icon="⚠"
        />
        <StatCard
          label="ALERTES CRITIQUES"
          value={criticalCount}
          sub="en direct"
          accent="var(--orange)"
          icon="◉"
        />
        <StatCard
          label="SCORE MOYEN"
          value={feed.length ? `${(feed.reduce((a,t) => a + (t.fraud_score||0), 0)/feed.length*100).toFixed(0)}%` : '—'}
          sub="sur les dernières tx"
          accent="var(--amber)"
          icon="◎"
        />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 380px', gap: 16 }}>
        {/* Score timeline */}
        <Panel title="SCORE FRAUDE — FLUX TEMPS RÉEL">
          <div style={{ padding: '16px 8px 8px' }}>
            <ResponsiveContainer width="100%" height={180}>
              <AreaChart data={feed.slice().reverse().map((tx, i) => ({
                i, score: +(tx.fraud_score * 100).toFixed(1),
                time: tx.created_at ? format(new Date(tx.created_at), 'HH:mm:ss') : '',
              }))}>
                <defs>
                  <linearGradient id="scoreGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%"  stopColor="var(--cyan)" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="var(--cyan)" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="time" hide />
                <YAxis domain={[0,100]} tick={{ fill:'var(--text-muted)', fontSize:10, fontFamily:'var(--font-mono)' }} width={30} />
                <Tooltip
                  contentStyle={{ background:'var(--bg-elevated)', border:'1px solid var(--border-soft)', borderRadius:4, fontFamily:'var(--font-mono)', fontSize:11 }}
                  formatter={v => [`${v}%`, 'Score']}
                />
                <Area type="monotone" dataKey="score" stroke="var(--cyan)" strokeWidth={1.5} fill="url(#scoreGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        {/* Risk distribution */}
        <Panel title="DISTRIBUTION RISQUE">
          <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
            {['critical','high','medium','low'].map(level => {
              const count = feed.filter(t => t.risk_level === level).length;
              const pct   = feed.length ? count / feed.length : 0;
              const colors = { critical:'var(--red)', high:'var(--orange)', medium:'var(--amber)', low:'var(--green)' };
              return (
                <div key={level}>
                  <div style={{ display:'flex', justifyContent:'space-between', marginBottom:5 }}>
                    <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.7rem', color: colors[level], letterSpacing:'0.08em' }}>
                      {level.toUpperCase()}
                    </span>
                    <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.7rem', color:'var(--text-muted)' }}>
                      {count} · {(pct*100).toFixed(0)}%
                    </span>
                  </div>
                  <div style={{ height:4, background:'var(--bg-hover)', borderRadius:2, overflow:'hidden' }}>
                    <div style={{
                      width:`${pct*100}%`, height:'100%',
                      background: colors[level],
                      boxShadow:`0 0 6px ${colors[level]}88`,
                      borderRadius:2, transition:'width 0.6s ease',
                    }} />
                  </div>
                </div>
              );
            })}
          </div>
        </Panel>
      </div>

      {/* Live feed table */}
      <Panel title="FLUX TRANSACTIONS EN DIRECT" style={{ marginTop: 16 }}
        action={
          <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.6rem', color:'var(--green)' }}>
            <span style={{ display:'inline-block', width:6, height:6, background:'var(--green)', borderRadius:'50%', marginRight:5, animation:'blink 1.5s infinite' }} />
            LIVE
          </span>
        }
      >
        {/* Table header */}
        <div style={{
          display:'grid', gridTemplateColumns:'130px 1fr 1fr 90px 120px 90px 90px',
          padding:'8px 16px', borderBottom:'1px solid var(--border-dim)',
          fontFamily:'var(--font-mono)', fontSize:'0.62rem', color:'var(--text-muted)',
          letterSpacing:'0.08em',
        }}>
          {['ID','SOURCE','DESTINATION','MONTANT','RISQUE','SCORE','STATUT'].map(h => (
            <span key={h}>{h}</span>
          ))}
        </div>

        <div style={{ maxHeight: 380, overflowY: 'auto' }}>
          {feed.length === 0 && (
            <div style={{ padding:32, textAlign:'center', color:'var(--text-muted)', fontFamily:'var(--font-mono)', fontSize:'0.75rem' }}>
              EN ATTENTE DE TRANSACTIONS...
            </div>
          )}
          {feed.map((tx, i) => (
            <div key={tx.id || i} style={{
              display:'grid',
              gridTemplateColumns:'130px 1fr 1fr 90px 120px 90px 90px',
              padding:'9px 16px',
              borderBottom:'1px solid var(--border-dim)',
              background: tx.risk_level === 'critical' ? 'rgba(244,63,94,0.04)' : 'transparent',
              animation: i === 0 ? 'fadeIn 0.3s ease' : 'none',
              transition:'background var(--transition)',
            }}
              onMouseEnter={e => e.currentTarget.style.background = 'var(--bg-hover)'}
              onMouseLeave={e => e.currentTarget.style.background = tx.risk_level === 'critical' ? 'rgba(244,63,94,0.04)' : 'transparent'}
            >
              <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.68rem', color:'var(--text-muted)', overflow:'hidden', textOverflow:'ellipsis' }}>
                {(tx.id || '').slice(0,12)}…
              </span>
              <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.68rem', color:'var(--text-secondary)', overflow:'hidden', textOverflow:'ellipsis' }}>
                {tx.source_account}
              </span>
              <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.68rem', color:'var(--text-secondary)', overflow:'hidden', textOverflow:'ellipsis' }}>
                {tx.destination_account}
              </span>
              <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.75rem', color:'var(--text-primary)' }}>
                {tx.amount?.toLocaleString('fr-FR', { maximumFractionDigits:0 })}€
              </span>
              <RiskBadge level={tx.risk_level} />
              <div style={{ paddingTop:2 }}>
                <ScoreBar score={tx.fraud_score || 0} height={3} />
                <span style={{ fontFamily:'var(--font-mono)', fontSize:'0.6rem', color:'var(--text-muted)' }}>
                  {((tx.fraud_score||0)*100).toFixed(0)}%
                </span>
              </div>
              <span style={{
                fontFamily:'var(--font-mono)', fontSize:'0.65rem',
                color: tx.status === 'validated' ? 'var(--green)'
                  : tx.status === 'blocked' ? 'var(--red)' : 'var(--text-muted)',
              }}>
                {tx.status?.toUpperCase()}
              </span>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}