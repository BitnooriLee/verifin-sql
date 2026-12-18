"""add reader role and row level security

Revision ID: dd8e8aa41bed
Revises: d7a62247e58e
Create Date: 2026-12-18 08:51:29.753824

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'dd8e8aa41bed'
down_revision: Union[str, Sequence[str], None] = 'd7a62247e58e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.execute("""
    CREATE ROLE app_reader NOLOGIN;
    GRANT USAGE ON SCHEMA public TO app_reader;
    GRANT SELECT ON advisors, customers, accounts, transactions, aml_flags TO app_reader;

    ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
    CREATE POLICY customers_by_advisor ON customers
        FOR SELECT TO app_reader
        USING (advisor_id = NULLIF(current_setting('app.advisor_id', true), '')::bigint);

    ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
    CREATE POLICY accounts_by_advisor ON accounts
        FOR SELECT TO app_reader
        USING (EXISTS (
        SELECT 1 FROM customers c
        WHERE c.id = accounts.customer_id
        AND c.advisor_id = NULLIF(current_setting('app.advisor_id', true), '')::bigint));

    ALTER TABLE transactions ENABLE ROW LEVEL SECURITY;
    CREATE POLICY transactions_by_advisor ON transactions 
        FOR SELECT TO app_reader
        USING (EXISTS (
        SELECT 1 FROM accounts a JOIN customers c ON c.id = a.customer_id
        WHERE a.id = transactions.account_id
        AND c.advisor_id = NULLIF(current_setting('app.advisor_id', true), '')::bigint));

    ALTER TABLE aml_flags ENABLE ROW LEVEL SECURITY;
    CREATE POLICY aml_flags_by_advisor ON aml_flags
        FOR SELECT TO app_reader
        USING (EXISTS (
        SELECT 1 FROM customers c
        WHERE c.id = aml_flags.customer_id
        AND c.advisor_id = NULLIF(current_setting('app.advisor_id', true), '')::bigint));
    """)


def downgrade():
    op.execute("""
    DROP POLICY aml_flags_by_advisor ON aml_flags;
    DROP POLICY transactions_by_advisor ON transactions;
    DROP POLICY accounts_by_advisor ON accounts;
    DROP POLICY customers_by_advisor ON customers;

    ALTER TABLE aml_flags DISABLE ROW LEVEL SECURITY;
    ALTER TABLE transactions DISABLE ROW LEVEL SECURITY;
    ALTER TABLE accounts DISABLE ROW LEVEL SECURITY;
    ALTER TABLE customers DISABLE ROW LEVEL SECURITY;

    REVOKE SELECT ON advisors, customers, accounts, transactions, aml_flags FROM app_reader;
    REVOKE USAGE ON SCHEMA public FROM app_reader;
    DROP ROLE app_reader;
    """)