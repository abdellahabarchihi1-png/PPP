import React, { useState, useEffect, useCallback, useRef } from 'react';
import { transactionAPI, createTransactionWS } from '../services/api'; // Ajout de l'import createTransactionWS
import { Panel, RiskBadge, ScoreBar, Btn, Spinner } from '../components/UI';
import { format } from 'date-fns';

const FILTERS = [
  { label: 'TOUT', value: '' },
  { label: 'CRITICAL', value: 'critical' },
  { label: 'HIGH', value: 'high' },
  { label: 'MEDIUM', value: 'medium' },
  { label: 'LOW', value: 'low' },
];

export default function TxFeed() {
  const [txs, setTxs]         = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter]   = useState('');
  const [page, setPage]       = useState(0);
  const [selected, setSelected] = useState(null);
  const [updating, setUpdating] = useState(null);
  const wsRef = useRef(null);
  const LIMIT = 30;

  // Charger les transactions depuis l'API REST (Historique/Filtres/Pagination)
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { limit: LIMIT, offset: page * LIMIT };
      if (filter) params.risk_level = filter;
      const { data } = await transactionAPI.list(params);
      setTxs(data?.transactions || []);
    } catch (err) {
      console.error("Erreur lors du chargement des transactions:", err);
    } finally { 
      setLoading(false); 
    }
  }, [filter, page]);

  useEffect(() => { 
    load(); 
  }, [load]);

  // Écoute du flux WebSocket en temps réel
  useEffect(() => {
    const ws = createTransactionWS(tx => {
      // On n'injecte en temps réel que si l'analyste est sur la première page
      if (page === 0) {
        // On vérifie si la transaction correspond au filtre de risque actif (ou si aucun filtre n'est sélectionné)
        if (!filter || tx.risk_level === filter) {
          setTxs(prev => [tx, ...prev].slice(0, LIMIT));
        }
      }
    });

    wsRef.current = ws;

    // Fermeture propre du canal à la fermeture du composant
    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, [filter, page]); // Se réinitialise si le filtre ou la page change pour appliquer la bonne logique d'interception

  const updateStatus = async (id, status) => {
    setUpdating(id);
    try {
      await transactionAPI.updateStatus(id, status);
      setTxs(prev => prev.map(t => t.id === id ? { ...t, status } : t));
      if (selected?.id === id) setSelected(s => ({ ...s, status }));
    } catch {}
    finally { setUpdating(null); }
  };

  return (
    <div style={{ padding: 24, display: 'grid', gridTemplateColumns: '1fr 340px', gap: 16, animation: 'fadeIn 0.3s ease' }}>
      {/* Main table */}
      <Panel title="JOURNAL DES TRANSACTIONS" action={
        <div style={{ display: 'flex', gap: 8 }}>
          {FILTERS.map(f => (
            <button key={f.value}
              onClick={() => { setFilter(f.value); setPage(0); }}
              style={{
                padding: '3px 10px',
                background: filter === f.value ? 'var(--cyan-dim)' : 'transparent',
                border: `1px solid ${filter === f.value ? 'var(--border-active)' : 'var(--border-dim)'}`,
                borderRadius: 3, cursor: 'pointer',
                color: filter === f.value ? 'var(--cyan)' : 'var(--text-muted)',
                fontFamily: 'var(--font-mono)', fontSize: '0.62rem',
                letterSpacing: '0.08em',
              }}
            > {f.label} </button>
          ))}
          <Btn small onClick={load}>↻</Btn>
        </div>
      }>
        {/* Header */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: '1fr 80px 80px 100px 80px',
          padding: '8px 14px', borderBottom: '1px solid var(--border-dim)',
          fontFamily: 'var(--font-mono)', fontSize: '0.62rem',
          color: 'var(--text-muted)', letterSpacing: '0.08em',
        }}>
          {['TRANSACTION','MONTANT','PAYS','RISQUE','STATUT'].map(h => <span key={h}>{h}</span>)}
        </div>

        <div style={{ maxHeight: 'calc(100vh - 200px)', overflowY: 'auto' }}>
          {loading && (
            <div style={{ padding: 32, display: 'flex', justifyContent: 'center' }}>
              <Spinner />
            </div>
          )}
          {!loading && txs.map((tx, i) => (
            <div key={tx.id || i}
              onClick={() => setSelected(tx)}
              style={{
                display: 'grid',
                gridTemplateColumns: '1fr 80px 80px 100px 80px',
                padding: '10px 14px',
                borderBottom: '1px solid var(--border-dim)',
                cursor: 'pointer',
                background: selected?.id === tx.id ? 'var(--cyan-dim)'
                  : tx.risk_level === 'critical' ? 'rgba(244,63,94,0.03)' : 'transparent',
                borderLeft: selected?.id === tx.id ? '2px solid var(--cyan)' : '2px solid transparent',
                transition: 'all var(--transition)',
                animation: (page === 0 && i === 0 && !loading) ? 'fadeIn 0.3s ease' : 'none',
              }}
              onMouseEnter={e => { if (selected?.id !== tx.id) e.currentTarget.style.background = 'var(--bg-hover)'; }}
              onMouseLeave={e => { if (selected?.id !== tx.id) e.currentTarget.style.background = tx.risk_level === 'critical' ? 'rgba(244,63,94,0.03)' : 'transparent'; }}
            >
              <div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--text-secondary)' }}>
                  {tx.source_account} → {tx.destination_account}
                </div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)', marginTop: 2 }}>
                  {tx.created_at ? format(new Date(tx.created_at), 'dd/MM HH:mm:ss') : ''}
                </div>
              </div>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.75rem', color: 'var(--text-primary)', alignSelf: 'center' }}>
                {tx.amount?.toLocaleString('fr-FR',{maximumFractionDigits:0})}€
              </span>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--text-muted)', alignSelf: 'center' }}>
                {tx.country}
              </span>
              <div style={{ alignSelf: 'center' }}>
                <RiskBadge level={tx.risk_level} score={tx.fraud_score} />
              </div>
              <span style={{
                fontFamily: 'var(--font-mono)', fontSize: '0.65rem', alignSelf: 'center',
                color: tx.status === 'validated' ? 'var(--green)'
                  : tx.status === 'blocked' ? 'var(--red)' : 'var(--text-muted)',
              }}>
                {tx.status?.toUpperCase()}
              </span>
            </div>
          ))}
        </div>

        {/* Pagination */}
        <div style={{ padding: '10px 14px', borderTop: '1px solid var(--border-dim)', display: 'flex', gap: 8 }}>
          <Btn small onClick={() => setPage(p => Math.max(0,p-1))} disabled={page === 0}>◀ PRÉC</Btn>
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--text-muted)', alignSelf: 'center', padding: '0 8px' }}>
            PAGE {page + 1}
          </span>
          <Btn small onClick={() => setPage(p => p+1)} disabled={txs.length < LIMIT}>SUIV ▶</Btn>
        </div>
      </Panel>

      {/* Detail panel */}
      <div>
        {selected ? (
          <Panel title="DÉTAIL TRANSACTION">
            <div style={{ padding: 16 }}>
              {/* Score */}
              <div style={{ marginBottom: 20, textAlign: 'center' }}>
                <div style={{
                  fontFamily: 'var(--font-display)',
                  fontSize: '3rem', fontWeight: 700,
                  color: selected.risk_level === 'critical' ? 'var(--red)'
                    : selected.risk_level === 'high' ? 'var(--orange)'
                    : selected.risk_level === 'medium' ? 'var(--amber)' : 'var(--green)',
                  lineHeight: 1,
                }}>
                  {((selected.fraud_score||0)*100).toFixed(0)}%
                </div>
                <div style={{ marginTop: 8 }}>
                  <RiskBadge level={selected.risk_level} />
                </div>
                <div style={{ marginTop: 10 }}>
                  <ScoreBar score={selected.fraud_score||0} height={6} />
                </div>
              </div>

              {/* Fields */}
              {[
                ['ID', (selected.id||'').slice(0,16)+'…'],
                ['MONTANT', `${selected.amount?.toLocaleString('fr-FR')} €`],
                ['SOURCE', selected.source_account],
                ['DESTINATION', selected.destination_account],
                ['PAYS', selected.country],
                ['HEURE UTC', selected.hour_utc + 'h'],
                ['STATUT', selected.status?.toUpperCase()],
                ['MODÈLE', selected.model_used],
                ['DATE', selected.created_at ? format(new Date(selected.created_at), 'dd/MM/yyyy HH:mm:ss') : '—'],
              ].map(([k, v]) => (
                <div key={k} style={{
                  display: 'flex', justifyContent: 'space-between',
                  padding: '6px 0', borderBottom: '1px solid var(--border-dim)',
                }}>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)', letterSpacing: '0.06em' }}>{k}</span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--text-secondary)' }}>{v}</span>
                </div>
              ))}

              {/* SHAP */}
              {selected.shap_explanations?.length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)', letterSpacing: '0.08em', marginBottom: 8 }}>
                    EXPLICATION IA (SHAP)
                  </div>
                  {selected.shap_explanations.slice(0,5).map((s, i) => (
                    <div key={i} style={{ marginBottom: 8 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 3 }}>
                        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
                          {s.description}
                        </span>
                        <span style={{
                          fontFamily: 'var(--font-mono)', fontSize: '0.65rem',
                          color: s.contribution > 0 ? 'var(--red)' : 'var(--green)',
                        }}>
                          {s.contribution > 0 ? '+' : ''}{(s.contribution * 100).toFixed(1)}%
                        </span>
                      </div>
                      <div style={{ height: 3, background: 'var(--bg-hover)', borderRadius: 2, overflow: 'hidden' }}>
                        <div style={{
                          width: `${Math.min(100, Math.abs(s.contribution) * 200)}%`,
                          height: '100%',
                          background: s.contribution > 0 ? 'var(--red)' : 'var(--green)',
                          borderRadius: 2,
                        }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Actions */}
              {selected.status === 'pending' || selected.status === 'reviewing' ? (
                <div style={{ display: 'flex', gap: 8, marginTop: 18 }}>
                  <Btn variant="success" style={{ flex: 1 }}
                    disabled={updating === selected.id}
                    onClick={() => updateStatus(selected.id, 'validated')}>
                    ✓ VALIDER
                  </Btn>
                  <Btn variant="danger" style={{ flex: 1 }}
                    disabled={updating === selected.id}
                    onClick={() => updateStatus(selected.id, 'blocked')}>
                    ✗ BLOQUER
                  </Btn>
                </div>
              ) : (
                <div style={{
                  marginTop: 18, padding: '10px', textAlign: 'center',
                  fontFamily: 'var(--font-mono)', fontSize: '0.68rem',
                  color: selected.status === 'validated' ? 'var(--green)' : 'var(--red)',
                  background: selected.status === 'validated' ? 'var(--green-dim)' : 'var(--red-dim)',
                  borderRadius: 'var(--radius-sm)',
                  border: `1px solid ${selected.status === 'validated' ? 'var(--green)33' : 'var(--red)33'}`,
                }}>
                  {selected.status === 'validated' ? '✓ TRANSACTION VALIDÉE' : '✗ TRANSACTION BLOQUÉE'}
                </div>
              )}
            </div>
          </Panel>
        ) : (
          <div style={{
            height: 200, display: 'flex', alignItems: 'center', justifyContent: 'center',
            border: '1px solid var(--border-dim)', borderRadius: 'var(--radius-md)',
            fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--text-muted)',
          }}>
            Sélectionner une transaction
          </div>
        )}
      </div>
    </div>
  );
}