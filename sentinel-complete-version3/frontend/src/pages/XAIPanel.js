import React, { useState, useEffect } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine } from 'recharts';
import { transactionAPI, mlAPI } from '../services/api';
import { Panel, RiskBadge, ScoreBar, Spinner, Btn } from '../components/UI';

export default function XAIPanel() {
  const [txs, setTxs]         = useState([]);
  const [selected, setSelected] = useState(null);
  const [modelInfo, setModelInfo] = useState(null);
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);

  useEffect(() => {
    Promise.all([
      transactionAPI.list({ limit: 50 }),
      mlAPI.modelInfo(),
    ]).then(([txR, mlR]) => {
      const txData = (txR.data?.transactions || []).filter(t => t.shap_explanations?.length > 0);
      setTxs(txData);
      if (txData[0]) setSelected(txData[0]);
      setModelInfo(mlR.data);
    }).catch(() => {}).finally(() => setLoading(false));
  }, []);

  const triggerRetrain = async () => {
    setTraining(true);
    try {
      await mlAPI.train();
      const { data } = await mlAPI.modelInfo();
      setModelInfo(data);
    } catch {}
    finally { setTraining(false); }
  };

  const shap = selected?.shap_explanations || [];
  const chartData = shap.map(s => ({
    name: s.description?.length > 22 ? s.description.slice(0,20)+'…' : s.description,
    fullName: s.description,
    contribution: +(s.contribution * 100).toFixed(2),
    value: s.value,
  })).sort((a, b) => b.contribution - a.contribution);

  return (
    <div style={{ padding: 24, animation: 'fadeIn 0.3s ease' }}>
      {/* Model info bar */}
      <div style={{
        display: 'flex', gap: 12, marginBottom: 16, flexWrap: 'wrap',
        padding: '12px 16px',
        background: 'var(--bg-surface)', border: '1px solid var(--border-dim)',
        borderRadius: 'var(--radius-md)',
        alignItems: 'center',
      }}>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--cyan)', letterSpacing: '0.1em' }}>
          ML ENGINE
        </div>
        {modelInfo ? (
          <>
            {[
              ['VERSION', modelInfo.version],
              ['ACCURACY', `${(modelInfo.accuracy*100).toFixed(1)}%`],
              ['AUC-ROC', `${(modelInfo.auc_roc*100).toFixed(1)}%`],
              ['SAMPLES', modelInfo.samples_trained?.toLocaleString()],
            ].map(([k, v]) => (
              <div key={k} style={{ marginLeft: 20 }}>
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)' }}>{k} </span>
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--text-primary)' }}>{v}</span>
              </div>
            ))}
            <div style={{ marginLeft: 'auto' }}>
              <Btn small onClick={triggerRetrain} disabled={training}>
                {training ? '⟳ ENTRAÎNEMENT…' : '⟳ RÉENTRAÎNER'}
              </Btn>
            </div>
          </>
        ) : <Spinner size={14} />}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '280px 1fr', gap: 16 }}>
        {/* TX list */}
        <Panel title="TRANSACTIONS AVEC XAI">
          <div style={{ maxHeight: 'calc(100vh - 220px)', overflowY: 'auto' }}>
            {loading && <div style={{ padding: 32, display: 'flex', justifyContent: 'center' }}><Spinner /></div>}
            {!loading && txs.length === 0 && (
              <div style={{ padding: 24, textAlign: 'center', fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--text-muted)' }}>
                Aucune transaction avec explication SHAP
              </div>
            )}
            {txs.map(tx => (
              <div key={tx.id}
                onClick={() => setSelected(tx)}
                style={{
                  padding: '10px 14px',
                  borderBottom: '1px solid var(--border-dim)',
                  cursor: 'pointer',
                  background: selected?.id === tx.id ? 'var(--cyan-dim)' : 'transparent',
                  borderLeft: `2px solid ${selected?.id === tx.id ? 'var(--cyan)' : 'transparent'}`,
                  transition: 'all var(--transition)',
                }}
                onMouseEnter={e => { if (selected?.id !== tx.id) e.currentTarget.style.background = 'var(--bg-hover)'; }}
                onMouseLeave={e => { if (selected?.id !== tx.id) e.currentTarget.style.background = 'transparent'; }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <RiskBadge level={tx.risk_level} />
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--text-secondary)' }}>
                    {((tx.fraud_score||0)*100).toFixed(0)}%
                  </span>
                </div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)', marginTop: 4 }}>
                  {tx.amount?.toLocaleString('fr-FR',{maximumFractionDigits:0})}€ · {tx.country}
                </div>
                <ScoreBar score={tx.fraud_score||0} height={2} />
              </div>
            ))}
          </div>
        </Panel>

        {/* XAI detail */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {selected ? (
            <>
              {/* Score header */}
              <Panel>
                <div style={{ padding: '18px 20px', display: 'flex', alignItems: 'center', gap: 24 }}>
                  <div style={{ textAlign: 'center', minWidth: 80 }}>
                    <div style={{
                      fontFamily: 'var(--font-display)', fontSize: '2.8rem', fontWeight: 700, lineHeight: 1,
                      color: selected.risk_level === 'critical' ? 'var(--red)'
                        : selected.risk_level === 'high' ? 'var(--orange)'
                        : selected.risk_level === 'medium' ? 'var(--amber)' : 'var(--green)',
                    }}>
                      {((selected.fraud_score||0)*100).toFixed(0)}%
                    </div>
                    <div style={{ marginTop: 6 }}><RiskBadge level={selected.risk_level} /></div>
                  </div>
                  <div style={{ flex: 1 }}>
                    {/* Human-readable explanation */}
                    <div style={{
                      padding: '10px 14px',
                      background: 'var(--bg-elevated)',
                      border: '1px solid var(--border-soft)',
                      borderRadius: 'var(--radius-sm)',
                      fontFamily: 'var(--font-mono)', fontSize: '0.72rem',
                      color: 'var(--text-secondary)', lineHeight: 1.7,
                    }}>
                      <span style={{ color: 'var(--cyan)' }}>SCORE {((selected.fraud_score||0)*100).toFixed(0)}%</span>
                      {' — Raisons principales : '}
                      {shap.slice(0,3).map((s, i) => (
                        <span key={i}>
                          <span style={{ color: s.contribution > 0 ? 'var(--red)' : 'var(--green)' }}>
                            {s.description}
                          </span>
                          {i < 2 && shap.length > i+1 ? ', ' : ''}
                        </span>
                      ))}
                    </div>
                    <div style={{ marginTop: 10, display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                      {[
                        ['Montant', `${selected.amount?.toLocaleString('fr-FR')} €`],
                        ['Pays', selected.country],
                        ['Heure UTC', `${selected.hour_utc}h`],
                        ['Modèle', selected.model_used],
                      ].map(([k, v]) => (
                        <div key={k}>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)' }}>{k} </span>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--text-secondary)' }}>{v}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </Panel>

              {/* SHAP bar chart */}
              <Panel title="CONTRIBUTIONS SHAP — IMPACT PAR FEATURE">
                <div style={{ padding: '16px 8px 8px' }}>
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={chartData} layout="vertical" margin={{ left: 20, right: 60 }}>
                      <XAxis type="number" domain={['auto','auto']}
                        tick={{ fill:'var(--text-muted)', fontSize:10, fontFamily:'var(--font-mono)' }}
                        tickFormatter={v => `${v > 0 ? '+' : ''}${v.toFixed(0)}%`}
                      />
                      <YAxis type="category" dataKey="name" width={160}
                        tick={{ fill:'var(--text-secondary)', fontSize:10, fontFamily:'var(--font-mono)' }}
                      />
                      <Tooltip
                        contentStyle={{ background:'var(--bg-elevated)', border:'1px solid var(--border-soft)', borderRadius:4, fontFamily:'var(--font-mono)', fontSize:11 }}
                        formatter={(v, _, props) => [
                          `${v > 0 ? '+' : ''}${v.toFixed(2)}%`,
                          props.payload.fullName,
                        ]}
                      />
                      <ReferenceLine x={0} stroke="var(--border-soft)" />
                      <Bar dataKey="contribution" radius={2}>
                        {chartData.map((entry, i) => (
                          <Cell key={i}
                            fill={entry.contribution > 0 ? '#f43f5e' : '#34d399'}
                            fillOpacity={0.8}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                  <div style={{ display: 'flex', justifyContent: 'center', gap: 24, marginTop: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <div style={{ width: 10, height: 10, background: 'var(--red)', borderRadius: 2 }} />
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>Augmente le risque</span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <div style={{ width: 10, height: 10, background: 'var(--green)', borderRadius: 2 }} />
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>Réduit le risque</span>
                    </div>
                  </div>
                </div>
              </Panel>

              {/* Feature values table */}
              <Panel title="VALEURS DES FEATURES">
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 0 }}>
                  {shap.map((s, i) => (
                    <div key={i} style={{
                      padding: '8px 14px',
                      borderBottom: '1px solid var(--border-dim)',
                      borderRight: i % 2 === 0 ? '1px solid var(--border-dim)' : 'none',
                    }}>
                      <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)', marginBottom: 2 }}>
                        {s.description}
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                          {typeof s.value === 'number' ? s.value.toFixed(3) : s.value}
                        </span>
                        <span style={{
                          fontFamily: 'var(--font-mono)', fontSize: '0.65rem',
                          color: s.contribution > 0 ? 'var(--red)' : 'var(--green)',
                        }}>
                          {s.contribution > 0 ? '↑' : '↓'} {Math.abs(s.contribution*100).toFixed(1)}%
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </Panel>
            </>
          ) : (
            <div style={{
              display: 'flex', alignItems: 'center', justifyContent: 'center', height: 300,
              border: '1px solid var(--border-dim)', borderRadius: 'var(--radius-md)',
              fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--text-muted)',
            }}>
              Sélectionner une transaction pour voir l'explication SHAP
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
