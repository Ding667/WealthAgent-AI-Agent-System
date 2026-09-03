-- 025: 用户财务数据表（与 ORM Financial* 模型对应）
CREATE TABLE IF NOT EXISTS financial_assets (
    id SERIAL PRIMARY KEY,
    user_id_fk INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    asset_type VARCHAR(50) DEFAULT 'other',
    amount DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS financial_holdings (
    id SERIAL PRIMARY KEY,
    user_id_fk INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    quantity DOUBLE PRECISION DEFAULT 0,
    market_value DOUBLE PRECISION NOT NULL DEFAULT 0,
    risk_level VARCHAR(30),
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS financial_cashflows (
    id SERIAL PRIMARY KEY,
    user_id_fk INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category VARCHAR(100) NOT NULL,
    amount DOUBLE PRECISION NOT NULL DEFAULT 0,
    flow_type VARCHAR(20) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS financial_goals (
    id SERIAL PRIMARY KEY,
    user_id_fk INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    target_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
    current_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
    target_date TIMESTAMP,
    status VARCHAR(30) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_financial_assets_user ON financial_assets(user_id_fk);
CREATE INDEX IF NOT EXISTS idx_financial_holdings_user ON financial_holdings(user_id_fk);
CREATE INDEX IF NOT EXISTS idx_financial_cashflows_user ON financial_cashflows(user_id_fk);
CREATE INDEX IF NOT EXISTS idx_financial_goals_user ON financial_goals(user_id_fk);
