-- «Hesab bağlantı kodları», the bank's block (D297): the settlement account of a group of
-- counterparties — a folder of the directory («Xarici təchizatçılar» → 531.2), as the
-- vendor posting group of Business Central. It says where a payment goes when no debt
-- says it (an advance to a new supplier). A counterparty is in one folder: one rule.

CREATE TABLE bank_operation_group_accounts (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    group_id   INTEGER NOT NULL,
    kind       TEXT NOT NULL CHECK (kind IN ('supplier', 'customer')),
    account_id INTEGER NOT NULL,
    PRIMARY KEY (company_id, group_id, kind),
    FOREIGN KEY (company_id, group_id) REFERENCES subconto_values(company_id, id)
        ON DELETE CASCADE,
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id)
);
CREATE INDEX bank_operation_group_accounts_account
    ON bank_operation_group_accounts (company_id, account_id);

CREATE TRIGGER bank_operation_group_accounts_integers_insert
BEFORE INSERT ON bank_operation_group_accounts
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.group_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_group_accounts: not an integer'); END;
CREATE TRIGGER bank_operation_group_accounts_integers_update
BEFORE UPDATE ON bank_operation_group_accounts
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.group_id IS NOT OLD.group_id AND typeof(NEW.group_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_group_accounts: not an integer'); END;
