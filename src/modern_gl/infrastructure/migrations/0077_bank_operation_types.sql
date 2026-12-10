-- The user's own kinds of bank operations (D282), as a posting group of Business Central or
-- a vendor group of SAP: «Kapital xərclər», «İcarə», «Mənfəət vergisi» under the built-in
-- nature that decides what the operation does (a supplier, a customer, a tax, a transfer…).
--
-- 1. bank_operation_types — the bank module's directory (D277, layer 1: no GL account).
-- 2. bank_operation_type_accounts — the book's rule (layer 3): the GL account a kind
--    posts to; none — the account by the nature's role and type, as before.
-- 3. bank_operation_typed — the kind an operation was given: the module's reports by kind,
--    and «as last time» for the counterparty.

CREATE TABLE bank_operation_types (
    id         INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    nature     TEXT NOT NULL
        CHECK (nature IN ('supplier', 'customer', 'tax', 'salary', 'fee', 'transfer', 'other')),
    name       TEXT NOT NULL CHECK (name <> ''),
    UNIQUE (company_id, id),
    UNIQUE (company_id, nature, name)
);

CREATE TABLE bank_operation_type_accounts (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    type_id    INTEGER NOT NULL,
    account_id INTEGER NOT NULL,
    PRIMARY KEY (company_id, type_id),
    FOREIGN KEY (company_id, type_id) REFERENCES bank_operation_types(company_id, id),
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id)
);
CREATE INDEX bank_operation_type_accounts_account
    ON bank_operation_type_accounts (company_id, account_id);

CREATE TABLE bank_operation_typed (
    company_id   INTEGER NOT NULL REFERENCES companies(id),
    operation_id INTEGER NOT NULL,
    type_id      INTEGER NOT NULL,
    PRIMARY KEY (company_id, operation_id),
    FOREIGN KEY (company_id, operation_id) REFERENCES bank_operations(company_id, id),
    FOREIGN KEY (company_id, type_id) REFERENCES bank_operation_types(company_id, id)
);
CREATE INDEX bank_operation_typed_type ON bank_operation_typed (company_id, type_id);

CREATE TRIGGER bank_operation_types_integers_insert BEFORE INSERT ON bank_operation_types
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_types: not an integer'); END;
CREATE TRIGGER bank_operation_types_integers_update BEFORE UPDATE ON bank_operation_types
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_types: not an integer'); END;

CREATE TRIGGER bank_operation_type_accounts_integers_insert
BEFORE INSERT ON bank_operation_type_accounts
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.type_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_type_accounts: not an integer'); END;
CREATE TRIGGER bank_operation_type_accounts_integers_update
BEFORE UPDATE ON bank_operation_type_accounts
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.type_id IS NOT OLD.type_id AND typeof(NEW.type_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_type_accounts: not an integer'); END;

CREATE TRIGGER bank_operation_typed_integers_insert BEFORE INSERT ON bank_operation_typed
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.operation_id) NOT IN ('integer', 'null')
   OR typeof(NEW.type_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_typed: not an integer'); END;
CREATE TRIGGER bank_operation_typed_integers_update BEFORE UPDATE ON bank_operation_typed
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.operation_id IS NOT OLD.operation_id AND typeof(NEW.operation_id) NOT IN ('integer', 'null'))
   OR (NEW.type_id IS NOT OLD.type_id AND typeof(NEW.type_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_typed: not an integer'); END;
