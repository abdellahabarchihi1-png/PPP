import { useEffect, useRef, useCallback } from 'react';
import { createBiometricWS } from '../services/api';

/**
 * useBiometric — collecte silencieuse des signaux comportementaux
 * Envoie des batches toutes les 3 secondes via WebSocket au Biometric Service
 */
export function useBiometric(sessionId, onScore) {
  const wsRef      = useRef(null);
  const bufferRef  = useRef({ keystrokes: [], mouse_moves: [], mouse_clicks: [], scrolls: [] });
  const lastKeyRef = useRef(null);
  const lastClickRef = useRef(null);
  const lastPosRef = useRef({ x: 0, y: 0, ts: 0 });

  // Flush buffer → WebSocket
  const flush = useCallback(() => {
    const buf = bufferRef.current;
    const total = buf.keystrokes.length + buf.mouse_moves.length +
                  buf.mouse_clicks.length + buf.scrolls.length;
    if (total === 0) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({
        ...buf,
        session_id: sessionId,
        collected_at: new Date().toISOString(),
      }));
    }
    bufferRef.current = { keystrokes: [], mouse_moves: [], mouse_clicks: [], scrolls: [] };
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) return;

    // Ouvrir WebSocket
    const ws = createBiometricWS(sessionId);
    wsRef.current = ws;

    ws.onmessage = e => {
      try {
        const data = JSON.parse(e.data);
        if (onScore) onScore(data);
      } catch {}
    };

    // ── Event listeners ───────────────────────────────────────────────────
    const onKeyDown = e => {
      lastKeyRef.current = { key: e.key, ts: performance.now() };
    };

    const onKeyUp = e => {
      const now = performance.now();
      if (lastKeyRef.current?.key === e.key) {
        const dwell_ms  = now - lastKeyRef.current.ts;
        const flight_ms = lastKeyRef.current.prevTs
          ? lastKeyRef.current.ts - lastKeyRef.current.prevTs : null;

        bufferRef.current.keystrokes.push({
          key: e.key.length === 1 ? 'char' : e.key, // anonymiser le caractère
          dwell_ms: Math.round(dwell_ms * 10) / 10,
          flight_ms: flight_ms ? Math.round(flight_ms * 10) / 10 : null,
          timestamp_ms: now,
        });

        lastKeyRef.current = { ...lastKeyRef.current, prevTs: lastKeyRef.current.ts };
      }
    };

    const onMouseMove = e => {
      const now = performance.now();
      const dx = e.clientX - lastPosRef.current.x;
      const dy = e.clientY - lastPosRef.current.y;
      const dt = now - lastPosRef.current.ts;
      if (dt < 16) return; // ~60fps max

      const dist  = Math.sqrt(dx * dx + dy * dy);
      const speed = dt > 0 ? dist / dt : 0;
      const angle = Math.atan2(dy, dx) * (180 / Math.PI);

      bufferRef.current.mouse_moves.push({
        x: e.clientX, y: e.clientY,
        speed_px_ms: Math.round(speed * 100) / 100,
        angle_deg:   Math.round(angle * 10) / 10,
        timestamp_ms: now,
      });

      // Garder max 50 moves dans le buffer
      if (bufferRef.current.mouse_moves.length > 50)
        bufferRef.current.mouse_moves.shift();

      lastPosRef.current = { x: e.clientX, y: e.clientY, ts: now };
    };

    const onMouseClick = e => {
      const now = performance.now();
      const timeSinceLast = lastClickRef.current ? now - lastClickRef.current : null;
      bufferRef.current.mouse_clicks.push({
        x: e.clientX, y: e.clientY,
        button: ['left','middle','right'][e.button] || 'left',
        time_since_last_click_ms: timeSinceLast ? Math.round(timeSinceLast) : null,
        timestamp_ms: now,
      });
      lastClickRef.current = now;
    };

    const onScroll = e => {
      const now = performance.now();
      bufferRef.current.scrolls.push({
        delta_y: e.deltaY,
        speed:   Math.abs(e.deltaY) / 16,
        timestamp_ms: now,
      });
    };

    document.addEventListener('keydown',   onKeyDown,   { passive: true });
    document.addEventListener('keyup',     onKeyUp,     { passive: true });
    document.addEventListener('mousemove', onMouseMove, { passive: true });
    document.addEventListener('click',     onMouseClick,{ passive: true });
    document.addEventListener('wheel',     onScroll,    { passive: true });

    // Flush toutes les 3 secondes
    const flushInterval = setInterval(flush, 3000);

    return () => {
      document.removeEventListener('keydown',   onKeyDown);
      document.removeEventListener('keyup',     onKeyUp);
      document.removeEventListener('mousemove', onMouseMove);
      document.removeEventListener('click',     onMouseClick);
      document.removeEventListener('wheel',     onScroll);
      clearInterval(flushInterval);
      ws.close();
    };
  }, [sessionId, flush, onScore]);
}
