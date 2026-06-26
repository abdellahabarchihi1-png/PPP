-- =============================================================
--  SENTINEL — Seed de données réalistes
--  Lance avec : docker exec -i sentinel-postgres psql -U sentinel -d sentinel_db < seed_data.sql
-- =============================================================

-- ─────────────────────────────────────────
--  TRANSACTIONS LÉGITIMES (faible risque)
-- ─────────────────────────────────────────

INSERT INTO transactions (account_from, account_to, amount, currency, transaction_type, country, channel, ip_address, fraud_score, risk_level, status, created_at) VALUES
('FR7630006000011234567890001', 'FR7630006000011234567890002', 125.50,  'EUR', 'payment',       'FR', 'web',    '192.168.1.10', 0.04, 'low',    'validated', NOW() - INTERVAL '5 hours'),
('FR7630006000011234567890003', 'FR7630006000011234567890004', 89.99,   'EUR', 'payment',       'FR', 'mobile', '192.168.1.11', 0.06, 'low',    'validated', NOW() - INTERVAL '4 hours 50 min'),
('MA0001000001234000001234567', 'FR7630006000011234567890005', 3200.00, 'EUR', 'transfer',      'MA', 'web',    '10.0.0.5',     0.18, 'low',    'validated', NOW() - INTERVAL '4 hours 30 min'),
('FR7630006000011234567890006', 'FR7630006000011234567890007', 450.00,  'EUR', 'payment',       'FR', 'mobile', '192.168.2.20', 0.07, 'low',    'validated', NOW() - INTERVAL '4 hours'),
('BE68539007547034',            'FR7630006000011234567890008', 1200.00, 'EUR', 'transfer',      'BE', 'web',    '10.1.1.1',     0.09, 'low',    'validated', NOW() - INTERVAL '3 hours 40 min'),
('FR7630006000011234567890009', 'FR7630006000011234567890010', 32.00,   'EUR', 'payment',       'FR', 'mobile', '192.168.3.5',  0.03, 'low',    'validated', NOW() - INTERVAL '3 hours 20 min'),
('DE89370400440532013000',      'FR7630006000011234567890011', 780.00,  'EUR', 'transfer',      'DE', 'web',    '10.2.3.4',     0.11, 'low',    'validated', NOW() - INTERVAL '3 hours'),
('FR7630006000011234567890012', 'FR7630006000011234567890013', 55.20,   'EUR', 'payment',       'FR', 'mobile', '192.168.4.1',  0.05, 'low',    'validated', NOW() - INTERVAL '2 hours 50 min'),
('CH9300762011623852957',       'FR7630006000011234567890014', 2100.00, 'CHF', 'wire_transfer', 'CH', 'web',    '10.3.1.2',     0.22, 'medium', 'validated', NOW() - INTERVAL '2 hours 30 min'),
('FR7630006000011234567890015', 'FR7630006000011234567890016', 199.00,  'EUR', 'payment',       'FR', 'web',    '192.168.5.10', 0.08, 'low',    'validated', NOW() - INTERVAL '2 hours'),
('ES9121000418450200051332',    'FR7630006000011234567890017', 640.00,  'EUR', 'transfer',      'ES', 'mobile', '10.4.2.3',     0.14, 'low',    'validated', NOW() - INTERVAL '1 hour 45 min'),
('FR7630006000011234567890018', 'FR7630006000011234567890019', 18.50,   'MAD', 'payment',       'MA', 'mobile', '192.168.6.1',  0.04, 'low',    'validated', NOW() - INTERVAL '1 hour 30 min'),
('FR7630006000011234567890020', 'FR7630006000011234567890021', 320.00,  'EUR', 'transfer',      'FR', 'web',    '192.168.7.2',  0.10, 'low',    'validated', NOW() - INTERVAL '1 hour 15 min'),
('DZ5800400101250040440002',    'FR7630006000011234567890022', 950.00,  'EUR', 'wire_transfer', 'DZ', 'web',    '10.5.3.4',     0.19, 'low',    'validated', NOW() - INTERVAL '1 hour'),
('FR7630006000011234567890023', 'FR7630006000011234567890024', 75.00,   'EUR', 'payment',       'FR', 'mobile', '192.168.8.5',  0.06, 'low',    'validated', NOW() - INTERVAL '50 min'),

-- ─────────────────────────────────────────
--  TRANSACTIONS MÉDIUM RISQUE
-- ─────────────────────────────────────────

('FR7630006000011234567890025', 'NG0000000000000000000000001', 4800.00,  'USD', 'wire_transfer', 'NG', 'web',    '185.1.2.3',    0.55, 'medium', 'reviewing', NOW() - INTERVAL '4 hours 10 min'),
('FR7630006000011234567890026', 'FR7630006000011234567890027', 9200.00,  'EUR', 'transfer',      'FR', 'web',    '192.168.9.1',  0.48, 'medium', 'reviewing', NOW() - INTERVAL '3 hours 30 min'),
('FR7630006000011234567890028', 'VE0000000000000000000000001', 3500.00,  'USD', 'wire_transfer', 'VE', 'web',    '45.33.12.8',   0.61, 'medium', 'reviewing', NOW() - INTERVAL '2 hours 20 min'),
('FR7630006000011234567890029', 'FR7630006000011234567890030', 6700.00,  'EUR', 'transfer',      'FR', 'mobile', '192.168.10.1', 0.42, 'medium', 'pending',   NOW() - INTERVAL '1 hour 10 min'),
('TN5904018104040426626673',    'FR7630006000011234567890031', 2800.00,  'EUR', 'wire_transfer', 'TN', 'web',    '41.22.5.10',   0.38, 'medium', 'pending',   NOW() - INTERVAL '45 min'),

-- ─────────────────────────────────────────
--  TRANSACTIONS HIGH RISQUE
-- ─────────────────────────────────────────

('FR7630006000011234567890032', 'KP0000000000000000000000001', 22000.00, 'USD', 'wire_transfer', 'KP', 'web',    '45.33.12.8',   0.82, 'high',     'blocked',   NOW() - INTERVAL '4 hours 5 min'),
('FR7630006000011234567890033', 'IR0000000000000000000000001', 18500.00, 'USD', 'wire_transfer', 'IR', 'web',    '185.99.1.1',   0.78, 'high',     'blocked',   NOW() - INTERVAL '3 hours 15 min'),
('FR7630006000011234567890034', 'SY0000000000000000000000001', 12000.00, 'USD', 'wire_transfer', 'SY', 'web',    '91.108.4.2',   0.76, 'high',     'blocked',   NOW() - INTERVAL '2 hours 10 min'),
('NG0000000000000000000000002', 'NG0000000000000000000000003', 8900.00,  'USD', 'transfer',      'NG', 'web',    '185.2.4.6',    0.80, 'high',     'blocked',   NOW() - INTERVAL '55 min'),
('FR7630006000011234567890035', 'MM0000000000000000000000001', 15000.00, 'USD', 'wire_transfer', 'MM', 'web',    '103.28.55.1',  0.77, 'high',     'reviewing', NOW() - INTERVAL '30 min'),

-- ─────────────────────────────────────────
--  TRANSACTIONS CRITIQUES (fraude avérée)
-- ─────────────────────────────────────────

('FR7630006000011234567890036', 'FR7630006000011234567890036', 4999.00,  'EUR', 'transfer',      'FR', 'web',    '185.220.101.5',  0.94, 'critical', 'blocked',   NOW() - INTERVAL '3 hours 55 min'),
('FR7630006000011234567890037', 'NG0000000000000000000000004', 55000.00, 'USD', 'wire_transfer', 'NG', 'web',    '185.220.101.6',  0.97, 'critical', 'blocked',   NOW() - INTERVAL '3 hours'),
('FR7630006000011234567890038', 'KP0000000000000000000000002', 87000.00, 'USD', 'wire_transfer', 'KP', 'web',    '45.142.212.100', 0.99, 'critical', 'blocked',   NOW() - INTERVAL '2 hours 5 min'),
('FR7630006000011234567890039', 'AF0000000000000000000000001', 32000.00, 'USD', 'wire_transfer', 'AF', 'web',    '194.165.16.5',   0.96, 'critical', 'blocked',   NOW() - INTERVAL '1 hour 40 min'),
('FR7630006000011234567890040', 'BY0000000000000000000000001', 41000.00, 'EUR', 'wire_transfer', 'BY', 'web',    '185.220.101.7',  0.93, 'critical', 'blocked',   NOW() - INTERVAL '25 min'),
('FR7630006000011234567890041', 'NG0000000000000000000000005', 29000.00, 'USD', 'wire_transfer', 'NG', 'web',    '45.142.212.101', 0.91, 'critical', 'reviewing', NOW() - INTERVAL '10 min'),

-- ─────────────────────────────────────────
--  TRANSACTIONS RÉCENTES (dashboard live)
-- ─────────────────────────────────────────

('FR7630006000011234567890042', 'FR7630006000011234567890043', 234.00,  'EUR', 'payment',       'FR', 'mobile', '192.168.11.1', 0.05, 'low',    'validated', NOW() - INTERVAL '8 min'),
('FR7630006000011234567890044', 'FR7630006000011234567890045', 1800.00, 'EUR', 'transfer',      'FR', 'web',    '192.168.12.2', 0.15, 'low',    'validated', NOW() - INTERVAL '6 min'),
('FR7630006000011234567890046', 'GH0000000000000000000000001', 7500.00, 'USD', 'wire_transfer', 'GH', 'web',    '154.72.1.1',   0.71, 'high',   'reviewing', NOW() - INTERVAL '4 min'),
('FR7630006000011234567890047', 'FR7630006000011234567890048', 67.00,   'EUR', 'payment',       'FR', 'mobile', '192.168.13.3', 0.03, 'low',    'validated', NOW() - INTERVAL '3 min'),
('FR7630006000011234567890049', 'SO0000000000000000000000001', 45000.00,'USD', 'wire_transfer', 'SO', 'web',    '196.201.1.5',  0.95, 'critical','pending',  NOW() - INTERVAL '1 min');

-- ─────────────────────────────────────────
--  ALERTES correspondantes
-- ─────────────────────────────────────────

INSERT INTO alerts (transaction_id, level, type, title, description, channels_sent, created_at)
SELECT
    t.id,
    t.risk_level,
    CASE t.risk_level
        WHEN 'critical' THEN 'FRAUD_RING'
        WHEN 'high'     THEN 'HIGH_AMOUNT_TRANSFER'
        ELSE 'SUSPICIOUS_PATTERN'
    END,
    CASE t.risk_level
        WHEN 'critical' THEN '🚨 Fraude critique détectée'
        WHEN 'high'     THEN '⚠️ Transaction à haut risque'
        ELSE '⚡ Schéma suspect identifié'
    END,
    'Score IA : ' || ROUND((t.fraud_score * 100)::numeric, 1) || '% — Compte : ' || t.account_from || ' → ' || t.amount || ' ' || t.currency || ' vers ' || t.country,
    CASE t.risk_level
        WHEN 'critical' THEN ARRAY['email','sms','push']
        WHEN 'high'     THEN ARRAY['email','push']
        ELSE ARRAY['push']
    END,
    t.created_at
FROM transactions t
WHERE t.risk_level IN ('high', 'critical')
ON CONFLICT DO NOTHING;

-- ─────────────────────────────────────────
--  VÉRIFICATION
-- ─────────────────────────────────────────

SELECT
    risk_level,
    status,
    COUNT(*) AS nb,
    ROUND(AVG(fraud_score)::numeric, 3) AS score_moyen,
    ROUND(AVG(amount)::numeric, 2) AS montant_moyen
FROM transactions
GROUP BY risk_level, status
ORDER BY risk_level DESC, status;