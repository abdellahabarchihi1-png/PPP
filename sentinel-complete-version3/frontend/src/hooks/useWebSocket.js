import { useState, useEffect, useCallback } from 'react';

export const useWebSocket = (url) => {
  const [data, setData] = useState(null);
  const [status, setStatus] = useState('CONNECTING');

  useEffect(() => {
    const ws = new WebSocket(url);

    ws.onopen = () => {
      console.log('🔌 Connecté au serveur de streaming SOC');
      setStatus('CONNECTED');
    };

    ws.onmessage = (event) => {
      try {
        const parsedData = JSON.parse(event.data);
        setData(parsedData);
      } catch (error) {
        console.error('Erreur lors du parsing des données WS:', error);
      }
    };

    ws.onclose = () => {
      console.log('❌ Déconnecté du serveur de streaming SOC');
      setStatus('DISCONNECTED');
    };

    ws.onerror = (error) => {
      console.error('Erreur WebSocket:', error);
      setStatus('ERROR');
    };

    return () => {
      ws.close();
    };
  }, [url]);

  return { data, status };
};