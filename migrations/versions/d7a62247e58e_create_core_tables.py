"""create core tables

Revision ID: d7a62247e58e
Revises: 
Create Date: 2026-12-17 08:20:27.678772

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7a62247e58e'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""

CREATE TABLE advisors(
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
name VARCHAR(255) NOT NULL
);


CREATE TABLE customers(
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
name VARCHAR(255) NOT NULL, 
national_id VARCHAR(255) NOT NULL UNIQUE,
date_of_birth DATE NOT NULL,
status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive','closed')),
advisor_id BIGINT NOT NULL REFERENCES advisors(id) ON DELETE RESTRICT,
email VARCHAR(255) UNIQUE,
phone VARCHAR(255) NOT NULL UNIQUE
);
CREATE INDEX idx_customers_advisor_id ON customers (advisor_id);


CREATE TABLE accounts(
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
account_type TEXT NOT NULL DEFAULT 'savings' CHECK (account_type IN ('savings', 'loan')),
status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive','closed')),
customer_id BIGINT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT
);
CREATE INDEX idx_account_customer_id ON accounts (customer_id);

CREATE TABLE transactions(
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
account_id BIGINT NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
amount NUMERIC(16,2) NOT NULL CHECK (amount > 0),
direction TEXT NOT NULL CHECK (direction IN ('credit', 'debit')),
currency CHAR(3) NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
occurred_at TIMESTAMPTZ NOT NULL,
memo TEXT
);

CREATE INDEX idx_transaction_account_id_occurred_at ON transactions (account_id, occurred_at);

CREATE TABLE aml_flags(
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
customer_id BIGINT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
reason VARCHAR(255) NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

);

CREATE INDEX idx_aml_flag_customer_id ON aml_flags (customer_id);

""")
   


def downgrade() -> None:
    op.execute("DROP TABLE transactions;")
    op.execute("DROP TABLE aml_flags;")
    op.execute("DROP TABLE accounts;")
    op.execute("DROP TABLE customers;")
    op.execute("DROP TABLE advisors;")
   

    
