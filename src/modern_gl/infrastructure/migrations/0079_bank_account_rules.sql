-- «Hesab bağlantı kodları», the bank's block (D294): where the bank's lines post, as the
-- company says it — not as the program guesses by the first account of a type.
--
-- 1. bank_operation_kind_accounts — the GL account of a built-in kind (a supplier, a
--    customer, the payroll, a tax whose budget code says nothing); none — the first account
--    of the kind's type, as before.
-- 2. bank_operation_tax_accounts — the GL account of a tax by its budget classification
--    code («114117»); answered once in a load's check, kept here.

CREATE TABLE bank_operation_kind_accounts (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    kind       TEXT NOT NULL CHECK (kind IN ('supplier', 'customer', 'salary', 'tax')),
    account_id INTEGER NOT NULL,
    PRIMARY KEY (company_id, kind),
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id)
);
CREATE INDEX bank_operation_kind_accounts_account
    ON bank_operation_kind_accounts (company_id, account_id);

CREATE TABLE bank_operation_tax_accounts (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    tax_code   TEXT NOT NULL CHECK (tax_code <> ''),
    account_id INTEGER NOT NULL,
    PRIMARY KEY (company_id, tax_code),
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id)
);
CREATE INDEX bank_operation_tax_accounts_account
    ON bank_operation_tax_accounts (company_id, account_id);

CREATE TRIGGER bank_operation_kind_accounts_integers_insert
BEFORE INSERT ON bank_operation_kind_accounts
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_kind_accounts: not an integer'); END;
CREATE TRIGGER bank_operation_kind_accounts_integers_update
BEFORE UPDATE ON bank_operation_kind_accounts
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_kind_accounts: not an integer'); END;

CREATE TRIGGER bank_operation_tax_accounts_integers_insert
BEFORE INSERT ON bank_operation_tax_accounts
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_tax_accounts: not an integer'); END;
CREATE TRIGGER bank_operation_tax_accounts_integers_update
BEFORE UPDATE ON bank_operation_tax_accounts
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_tax_accounts: not an integer'); END;
