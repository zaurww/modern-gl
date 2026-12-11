-- The account on the other side of a statement's line, as the bank names it (D303), and
-- what the company says of an account the bank calls its own and it has no statement of:
-- a loan account («Əsas borc» to one IBAN, «Faiz» to another) is no bank account of the
-- books. The rule — «Hesab bağlantı kodları», the bank's block: lines to that IBAN go to
-- the GL account; '' — the bank named none.

ALTER TABLE bank_operations ADD COLUMN party_iban TEXT NOT NULL DEFAULT '';
CREATE INDEX bank_operations_party_iban ON bank_operations (company_id, party_iban);

CREATE TABLE bank_operation_iban_accounts (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    iban       TEXT NOT NULL CHECK (iban <> ''),
    account_id INTEGER NOT NULL,
    PRIMARY KEY (company_id, iban),
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id)
);
CREATE INDEX bank_operation_iban_accounts_account
    ON bank_operation_iban_accounts (company_id, account_id);

CREATE TRIGGER bank_operation_iban_accounts_integers_insert
BEFORE INSERT ON bank_operation_iban_accounts
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_iban_accounts: not an integer'); END;
CREATE TRIGGER bank_operation_iban_accounts_integers_update
BEFORE UPDATE ON bank_operation_iban_accounts
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_iban_accounts: not an integer'); END;
