import React, { useState, useRef } from 'react';
import { kycAPI } from '../services/api';
import { Panel, Btn, Spinner } from '../components/UI';
import { useAuth } from '../hooks/useAuth';

export default function KYCPage() {
  const { user } = useAuth();
  const [file, setFile]           = useState(null);
  const [docType, setDocType]     = useState('passport');
  const [uploading, setUploading] = useState(false);
  const [result, setResult]       = useState(null);
  const [error, setError]         = useState('');
  const [checking, setChecking]   = useState(false);
  const [statusData, setStatusData] = useState(null);
  const fileRef = useRef(null);

  const handleFile = (e) => {
    const f = e.target.files?.[0];
    if (f) { setFile(f); setResult(null); setError(''); }
  };

  const upload = async () => {
    if (!file) return;
    setUploading(true); setError('');
    try {
      const { data } = await kycAPI.upload(file, docType);
      setResult(data);
    } catch (e) {
      setError(e.response?.data?.detail || 'Erreur lors du téléchargement');
    } finally { setUploading(false); }
  };

  const checkStatus = async () => {
    if (!user?.id) return;
    setChecking(true);
    try {
      const { data } = await kycAPI.status(user.id);
      setStatusData(data);
    } catch { setStatusData(null); }
    finally { setChecking(false); }
  };

  const statusColor = (s) => ({
    approved: 'var(--green)', rejected: 'var(--red)',
    processing: 'var(--amber)', pending: 'var(--text-muted)',
  }[s] || 'var(--text-muted)');

  return (
    <div style={{ padding: 24, maxWidth: 800, animation: 'fadeIn 0.3s ease' }}>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>

        {/* Upload */}
        <Panel title="VÉRIFICATION KYC — UPLOAD DOCUMENT">
          <div style={{ padding: 20 }}>
            <div style={{ marginBottom: 16 }}>
              <label style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--text-muted)', letterSpacing: '0.08em', display: 'block', marginBottom: 6 }}>
                TYPE DE DOCUMENT
              </label>
              <select value={docType} onChange={e => setDocType(e.target.value)} style={{
                width: '100%', padding: '8px 12px',
                background: 'var(--bg-elevated)', border: '1px solid var(--border-soft)',
                borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)',
                fontFamily: 'var(--font-mono)', fontSize: '0.78rem', outline: 'none',
              }}>
                <option value="passport">Passeport</option>
                <option value="id_card">Carte d'identité</option>
                <option value="driver_license">Permis de conduire</option>
              </select>
            </div>

            {/* Drop zone */}
            <div
              onClick={() => fileRef.current?.click()}
              style={{
                border: `2px dashed ${file ? 'var(--cyan)' : 'var(--border-soft)'}`,
                borderRadius: 'var(--radius-md)', padding: '28px 20px',
                textAlign: 'center', cursor: 'pointer',
                background: file ? 'var(--cyan-dim)' : 'var(--bg-elevated)',
                transition: 'all var(--transition)', marginBottom: 16,
              }}
              onMouseEnter={e => { if (!file) e.currentTarget.style.borderColor = 'var(--border-active)'; }}
              onMouseLeave={e => { if (!file) e.currentTarget.style.borderColor = 'var(--border-soft)'; }}
            >
              <input ref={fileRef} type="file" accept="image/*,.pdf" onChange={handleFile} style={{ display: 'none' }} />
              <div style={{ fontSize: '1.8rem', marginBottom: 8, opacity: file ? 1 : 0.3 }}>◆</div>
              {file ? (
                <>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.75rem', color: 'var(--cyan)' }}>{file.name}</div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {(file.size / 1024).toFixed(0)} KB
                  </div>
                </>
              ) : (
                <>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                    Cliquer pour sélectionner
                  </div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    JPG, PNG, PDF — max 10 MB
                  </div>
                </>
              )}
            </div>

            {error && (
              <div style={{
                padding: '8px 12px', marginBottom: 12,
                background: 'var(--red-dim)', border: '1px solid var(--red)33',
                borderRadius: 'var(--radius-sm)',
                fontFamily: 'var(--font-mono)', fontSize: '0.68rem', color: 'var(--red)',
              }}>{error}</div>
            )}

            <Btn variant="primary" onClick={upload} disabled={!file || uploading} style={{ width: '100%' }}>
              {uploading ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}><Spinner size={14} /> VÉRIFICATION EN COURS…</span> : 'SOUMETTRE POUR VÉRIFICATION'}
            </Btn>
          </div>
        </Panel>

        {/* Result + Status */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {/* Upload result */}
          {result && (
            <Panel title="RÉSULTAT VÉRIFICATION">
              <div style={{ padding: 16 }}>
                <div style={{
                  textAlign: 'center', padding: '20px 0',
                  borderBottom: '1px solid var(--border-dim)', marginBottom: 16,
                }}>
                  <div style={{ fontSize: '2.5rem', marginBottom: 8 }}>
                    {result.status === 'approved' ? '✓' : result.status === 'rejected' ? '✗' : '⟳'}
                  </div>
                  <div style={{
                    fontFamily: 'var(--font-display)', fontSize: '1.3rem', fontWeight: 700,
                    color: statusColor(result.status), letterSpacing: '0.1em',
                  }}>
                    {result.status?.toUpperCase()}
                  </div>
                </div>

                {[
                  ['ID VÉRIFICATION', result.verification_id?.slice(0,16)+'…'],
                  ['SCORE CONFIANCE', result.confidence_score ? `${(result.confidence_score*100).toFixed(1)}%` : '—'],
                  ['RAISON REJET', result.rejection_reason || '—'],
                ].map(([k, v]) => (
                  <div key={k} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border-dim)' }}>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>{k}</span>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--text-secondary)' }}>{v}</span>
                  </div>
                ))}

                {/* Confidence bar */}
                {result.confidence_score > 0 && (
                  <div style={{ marginTop: 12 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 5 }}>
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', color: 'var(--text-muted)' }}>SCORE CONFIANCE</span>
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: statusColor(result.status) }}>
                        {(result.confidence_score*100).toFixed(1)}%
                      </span>
                    </div>
                    <div style={{ height: 4, background: 'var(--bg-hover)', borderRadius: 2 }}>
                      <div style={{
                        width: `${result.confidence_score*100}%`, height: '100%',
                        background: statusColor(result.status), borderRadius: 2,
                        transition: 'width 0.8s ease',
                      }} />
                    </div>
                  </div>
                )}
              </div>
            </Panel>
          )}

          {/* Current KYC status */}
          <Panel title="STATUT KYC ACTUEL" action={
            <Btn small onClick={checkStatus} disabled={checking}>
              {checking ? <Spinner size={10} /> : '↻ RAFRAÎCHIR'}
            </Btn>
          }>
            <div style={{ padding: 16 }}>
              <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 14 }}>
                <div style={{
                  width: 44, height: 44, borderRadius: '50%',
                  background: 'var(--bg-elevated)',
                  border: `2px solid ${user?.kyc_status === 'verified' ? 'var(--green)' : 'var(--border-soft)'}`,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontFamily: 'var(--font-mono)', fontSize: '1rem',
                  color: user?.kyc_status === 'verified' ? 'var(--green)' : 'var(--text-muted)',
                }}>
                  {user?.kyc_status === 'verified' ? '✓' : '?'}
                </div>
                <div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem', color: 'var(--text-primary)' }}>
                    {user?.username}
                  </div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: statusColor(user?.kyc_status), marginTop: 2 }}>
                    KYC {user?.kyc_status?.toUpperCase()}
                  </div>
                </div>
              </div>

              {statusData && (
                <div style={{ background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)', padding: '10px 12px' }}>
                  {[
                    ['STATUT', statusData.status?.toUpperCase()],
                    ['CONFIANCE', statusData.confidence_score ? `${(statusData.confidence_score*100).toFixed(1)}%` : '—'],
                  ].map(([k, v]) => (
                    <div key={k} style={{ display: 'flex', justifyContent: 'space-between', padding: '4px 0' }}>
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.62rem', color: 'var(--text-muted)' }}>{k}</span>
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.68rem', color: 'var(--text-secondary)' }}>{v}</span>
                    </div>
                  ))}
                </div>
              )}

              {!statusData && (
                <Btn small onClick={checkStatus} style={{ width: '100%', marginTop: 8 }}>
                  VÉRIFIER LE STATUT
                </Btn>
              )}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
