-- 030: 财务金额列 Double Precision -> Numeric(18,2)，消除浮点误差
-- 幂等：重复执行时 numeric -> numeric 转换仍会成功，不会报错。
ALTER TABLE financial_assets   ALTER COLUMN amount         TYPE numeric(18,2) USING amount::numeric(18,2);
ALTER TABLE financial_holdings ALTER COLUMN market_value   TYPE numeric(18,2) USING market_value::numeric(18,2);
ALTER TABLE financial_cashflows ALTER COLUMN amount        TYPE numeric(18,2) USING amount::numeric(18,2);
ALTER TABLE financial_goals    ALTER COLUMN target_amount  TYPE numeric(18,2) USING target_amount::numeric(18,2);
ALTER TABLE financial_goals    ALTER COLUMN current_amount TYPE numeric(18,2) USING current_amount::numeric(18,2);
