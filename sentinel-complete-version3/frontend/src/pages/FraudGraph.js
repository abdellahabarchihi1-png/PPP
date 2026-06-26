import React, { useState, useEffect, useRef, useCallback } from 'react';
import * as d3 from 'd3';
import { graphAPI } from '../services/api';
import { Panel, Btn, RiskBadge, Spinner } from '../components/UI';

export default function FraudGraph() {
  const [accountId, setAccountId]   = useState('');
  const [inputVal, setInputVal]     = useState('');
  const [graphData, setGraphData]   = useState(null);
  const [rings, setRings]           = useState([]);
  const [loading, setLoading]       = useState(false);
  const [topAccounts, setTopAccounts] = useState([]);
  const svgRef = useRef(null);
  const simRef = useRef(null);

  // Charger les comptes à risque au démarrage
  useEffect(() => {
    graphAPI.fraudRings(0.5).then(r => {
      setTopAccounts(r.data?.fraud_accounts?.slice(0, 10) || []);
    }).catch(() => {});
  }, []);

  const search = async (id) => {
    const target = id || accountId;
    if (!target) return;
    setAccountId(target);
    setInputVal(target);
    setLoading(true);
    try {
      const { data } = await graphAPI.accountGraph(target, 2);
      setGraphData(data);
      setRings(data.fraud_rings || []);
    } catch {
      setGraphData(null);
      setRings([]);
    } finally {
      setLoading(false);
    }
  };

  // D3 render
  useEffect(() => {
    if (!graphData || !svgRef.current) return;
    const { nodes = [], relationships = [] } = graphData;
    if (nodes.length === 0) return;

    const el = svgRef.current;
    const W = el.clientWidth || 600;
    const H = el.clientHeight || 420;

    d3.select(el).selectAll('*').remove();

    const svg = d3.select(el)
      .attr('viewBox', `0 0 ${W} ${H}`)
      .style('background', 'transparent');

    // Defs: arrowhead
    svg.append('defs').append('marker')
      .attr('id', 'arrow')
      .attr('viewBox', '0 -4 8 8')
      .attr('refX', 20).attr('refY', 0)
      .attr('markerWidth', 6).attr('markerHeight', 6)
      .attr('orient', 'auto')
      .append('path')
      .attr('d', 'M0,-4L8,0L0,4')
      .attr('fill', 'rgba(56,189,248,0.5)');

    const nodeMap = {};
    nodes.forEach(n => {
      nodeMap[n.id] = n;
    });

    const d3Nodes = nodes.map(n => ({ ...n, x: W/2 + Math.random()*80-40, y: H/2 + Math.random()*80-40 }));
    const d3Links = relationships.map(r => ({
      source: r.source, target: r.target,
      amount: r.amount, score: r.score,
    }));

    if (simRef.current) simRef.current.stop();

    const sim = d3.forceSimulation(d3Nodes)
      .force('link', d3.forceLink(d3Links).id(d => d.id).distance(90))
      .force('charge', d3.forceManyBody().strength(-180))
      .force('center', d3.forceCenter(W/2, H/2))
      .force('collision', d3.forceCollide(28));
    simRef.current = sim;

    const link = svg.append('g').selectAll('line')
      .data(d3Links).join('line')
      .attr('stroke', d => (d.score||0) >= 0.75 ? 'rgba(244,63,94,0.6)' : 'rgba(56,189,248,0.25)')
      .attr('stroke-width', d => Math.max(1, (d.score||0) * 2))
      .attr('marker-end', 'url(#arrow)');

    const linkLabel = svg.append('g').selectAll('text')
      .data(d3Links.filter(d => d.amount)).join('text')
      .attr('fill', 'rgba(148,163,184,0.6)')
      .attr('font-size', 9)
      .attr('font-family', 'Share Tech Mono, monospace')
      .attr('text-anchor', 'middle')
      .text(d => d.amount ? `${(d.amount/1000).toFixed(0)}k€` : '');

    const node = svg.append('g').selectAll('g')
      .data(d3Nodes).join('g')
      .attr('cursor', 'pointer')
      .call(d3.drag()
        .on('start', (ev, d) => { if (!ev.active) sim.alphaTarget(0.3).restart(); d.fx=d.x; d.fy=d.y; })
        .on('drag',  (ev, d) => { d.fx=ev.x; d.fy=ev.y; })
        .on('end',   (ev, d) => { if (!ev.active) sim.alphaTarget(0); d.fx=null; d.fy=null; })
      );

    const isFraudulent = d => (d.fraud_count || 0) >= 3 || d.id === accountId;
    const nodeColor = d => isFraudulent(d) ? '#f43f5e' : d.id === accountId ? '#38bdf8' : '#64748b';

    // Cercle externe (glow pour les fraudes)
    node.filter(d => isFraudulent(d)).append('circle')
      .attr('r', 18)
      .attr('fill', 'none')
      .attr('stroke', '#f43f5e')
      .attr('stroke-width', 1)
      .attr('stroke-dasharray', '3,3')
      .attr('opacity', 0.5);

    node.append('circle')
      .attr('r', 13)
      .attr('fill', d => nodeColor(d) + '22')
      .attr('stroke', nodeColor)
      .attr('stroke-width', 1.5);

    node.append('text')
      .attr('text-anchor', 'middle')
      .attr('dy', '0.35em')
      .attr('fill', nodeColor)
      .attr('font-size', 9)
      .attr('font-family', 'Share Tech Mono, monospace')
      .text(d => (d.id||'').slice(-4));

    node.append('title').text(d => `${d.id}\nFraudes: ${d.fraud_count||0}`);

    // Label sous nœud
    node.append('text')
      .attr('text-anchor', 'middle')
      .attr('dy', 26)
      .attr('fill', 'rgba(148,163,184,0.5)')
      .attr('font-size', 8)
      .attr('font-family', 'Share Tech Mono, monospace')
      .text(d => d.id.length > 10 ? d.id.slice(0,8)+'…' : d.id);

    // Click → charger sous-graphe
    node.on('click', (_, d) => { if (d.id !== accountId) search(d.id); });

    sim.on('tick', () => {
      link
        .attr('x1', d => d.source.x).attr('y1', d => d.source.y)
        .attr('x2', d => d.target.x).attr('y2', d => d.target.y);
      linkLabel
        .attr('x', d => ((d.source.x||0) + (d.target.x||0)) / 2)
        .attr('y', d => ((d.source.y||0) + (d.target.y||0)) / 2);
      node.attr('transform', d => `translate(${d.x},${d.y})`);
    });

    return () => sim.stop();
  }, [graphData, accountId]);

  return (
    <div style={{ padding: 24, animation: 'fadeIn 0.3s ease' }}>
      {/* Search bar */}
      <div style={{ display: 'flex', gap: 10, marginBottom: 16 }}>
        <input
          value={inputVal}
          onChange={e => setInputVal(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && search(inputVal)}
          placeholder="ID du compte à analyser…"
          style={{
            flex: 1, padding: '9px 14px',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-soft)',
            borderRadius: 'var(--radius-sm)',
            color: 'var(--text-primary)',
            fontFamily: 'var(--font-mono)', fontSize: '0.8rem',
            outline: 'none',
          }}
          onFocus={e => e.target.style.borderColor = 'var(--cyan)'}
          onBlur={e => e.target.style.borderColor = 'var(--border-soft)'}
        />
        <Btn variant="primary" onClick={() => search(inputVal)} disabled={loading}>
          {loading ? '…' : 'ANALYSER'}
        </Btn>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 300px', gap: 16 }}>
        {/* Graph */}
        <Panel title={`GRAPHE DE FRAUDE${accountId ? ' — ' + accountId : ''}`}>
          <div style={{ position: 'relative', height: 480 }}>
            {loading && (
              <div style={{
                position: 'absolute', inset: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: 'rgba(10,14,26,0.7)', zIndex: 2,
              }}>
                <Spinner size={32} />
              </div>
            )}
            {!graphData && !loading && (
              <div style={{
                height: '100%', display: 'flex', flexDirection: 'column',
                alignItems: 'center', justifyContent: 'center',
                color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', fontSize: '0.75rem', gap: 16,
              }}>
                <div style={{ fontSize: '2rem', opacity: 0.2 }}>◉</div>
                Entrez un ID de compte pour visualiser son graphe de transactions
              </div>
            )}
            <svg ref={svgRef} style={{ width: '100%', height: '100%' }} />
          </div>
          {/* Legend */}
          <div style={{ padding: '10px 16px', borderTop: '1px solid var(--border-dim)', display: 'flex', gap: 20 }}>
            {[
              { color: 'var(--cyan)', label: 'Compte analysé' },
              { color: '#64748b', label: 'Compte lié' },
              { color: 'var(--red)', label: 'Compte suspect (≥3 fraudes)' },
            ].map(item => (
              <div key={item.label} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <div style={{ width: 8, height: 8, borderRadius: '50%', background: item.color }} />
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>
                  {item.label}
                </span>
              </div>
            ))}
          </div>
        </Panel>

        {/* Right column */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {/* Fraud rings */}
          <Panel title="FRAUD RINGS DÉTECTÉS">
            <div style={{ padding: 12, maxHeight: 240, overflowY: 'auto' }}>
              {rings.length === 0 ? (
                <div style={{ color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', fontSize: '0.68rem', padding: '12px 0', textAlign: 'center' }}>
                  {graphData ? 'Aucun fraud ring détecté' : '—'}
                </div>
              ) : rings.map(ring => (
                <div key={ring.ring_id} style={{
                  marginBottom: 10, padding: '10px 12px',
                  background: 'var(--bg-elevated)',
                  border: `1px solid ${ring.risk_score >= 0.75 ? 'var(--red)33' : 'var(--border-dim)'}`,
                  borderRadius: 'var(--radius-sm)',
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 5 }}>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--orange)', letterSpacing: '0.06em' }}>
                      {ring.detection_type?.toUpperCase()}
                    </span>
                    <RiskBadge level={ring.risk_score >= 0.75 ? 'high' : 'medium'} score={ring.risk_score} />
                  </div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>
                    {ring.accounts?.length} comptes · {ring.total_amount?.toLocaleString('fr-FR',{maximumFractionDigits:0})}€
                  </div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)', marginTop: 4, opacity: 0.6 }}>
                    {ring.accounts?.slice(0,3).join(', ')}{ring.accounts?.length > 3 ? `… +${ring.accounts.length-3}` : ''}
                  </div>
                </div>
              ))}
            </div>
          </Panel>

          {/* Top suspect accounts */}
          <Panel title="COMPTES SUSPECTS">
            <div style={{ maxHeight: 220, overflowY: 'auto' }}>
              {topAccounts.map((acc, i) => (
                <div key={acc.account_id}
                  onClick={() => search(acc.account_id)}
                  style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                    padding: '8px 14px', borderBottom: '1px solid var(--border-dim)',
                    cursor: 'pointer', transition: 'background var(--transition)',
                  }}
                  onMouseEnter={e => e.currentTarget.style.background = 'var(--bg-hover)'}
                  onMouseLeave={e => e.currentTarget.style.background = 'transparent'}
                >
                  <div>
                    <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.68rem', color: 'var(--text-secondary)' }}>
                      {acc.account_id}
                    </div>
                    <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)', marginTop: 2 }}>
                      {acc.total_sent?.toLocaleString('fr-FR',{maximumFractionDigits:0})}€ envoyés
                    </div>
                  </div>
                  <div style={{
                    fontFamily: 'var(--font-mono)', fontSize: '0.7rem',
                    color: 'var(--red)',
                    background: 'var(--red-dim)', padding: '2px 8px',
                    borderRadius: 3,
                  }}>
                    ×{acc.fraud_count}
                  </div>
                </div>
              ))}
              {topAccounts.length === 0 && (
                <div style={{ padding: 16, textAlign: 'center', fontFamily: 'var(--font-mono)', fontSize: '0.68rem', color: 'var(--text-muted)' }}>
                  Aucune donnée disponible
                </div>
              )}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
