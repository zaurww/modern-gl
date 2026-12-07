-- What the bank says is a fact (D-new): a line of a bank's statement — loaded from a file or
-- from the portal — keeps its amount by the bank, and a line the user deletes stays in the
-- statement, to be restored.
--
-- 1. bank_operations.bank_amount — the amount by the bank, minor units of the operation's
--    currency; NULL — typed by hand, nobody else to ask. A posted operation's lines add up
--    to it (application/bank/facts.py). The lines loaded before keep what they have now: a
--    file loaded again says what the bank's amount is.
-- 2. bank_operation_removals — a bank's line the user deleted: its operation and GL
--    document are gone, the row keeps what the bank said and the operation as it was
--    entered (`payload`, JSON) to bring it back. `is_duplicate` — the bank's file had the
--    line twice: it is not money missing from the books.

ALTER TABLE bank_operations ADD COLUMN bank_amount INTEGER CHECK (bank_amount > 0);

UPDATE bank_operations
SET bank_amount = (SELECT SUM(l.amount) FROM bank_operation_lines l
                   WHERE l.company_id = bank_operations.company_id
                     AND l.operation_id = bank_operations.id)
WHERE reference <> ''
  AND (SELECT SUM(l.amount) FROM bank_operation_lines l
       WHERE l.company_id = bank_operations.company_id
         AND l.operation_id = bank_operations.id) > 0;

DROP TRIGGER bank_operations_integers_insert;
DROP TRIGGER bank_operations_integers_update;

CREATE TRIGGER bank_operations_integers_insert BEFORE INSERT ON bank_operations
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.document_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
   OR typeof(NEW.sc1) NOT IN ('integer', 'null')
   OR typeof(NEW.sc2) NOT IN ('integer', 'null')
   OR typeof(NEW.sc3) NOT IN ('integer', 'null')
   OR typeof(NEW.currency_id) NOT IN ('integer', 'null')
   OR typeof(NEW.counterparty_id) NOT IN ('integer', 'null')
   OR typeof(NEW.is_checked) NOT IN ('integer', 'null')
   OR typeof(NEW.bank_amount) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operations: not an integer'); END;

CREATE TRIGGER bank_operations_integers_update BEFORE UPDATE ON bank_operations
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.document_id IS NOT OLD.document_id AND typeof(NEW.document_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
   OR (NEW.sc1 IS NOT OLD.sc1 AND typeof(NEW.sc1) NOT IN ('integer', 'null'))
   OR (NEW.sc2 IS NOT OLD.sc2 AND typeof(NEW.sc2) NOT IN ('integer', 'null'))
   OR (NEW.sc3 IS NOT OLD.sc3 AND typeof(NEW.sc3) NOT IN ('integer', 'null'))
   OR (NEW.currency_id IS NOT OLD.currency_id AND typeof(NEW.currency_id) NOT IN ('integer', 'null'))
   OR (NEW.counterparty_id IS NOT OLD.counterparty_id AND typeof(NEW.counterparty_id) NOT IN ('integer', 'null'))
   OR (NEW.is_checked IS NOT OLD.is_checked AND typeof(NEW.is_checked) NOT IN ('integer', 'null'))
   OR (NEW.bank_amount IS NOT OLD.bank_amount AND typeof(NEW.bank_amount) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operations: not an integer'); END;

CREATE TABLE bank_operation_removals (
    id           INTEGER PRIMARY KEY,
    company_id   INTEGER NOT NULL REFERENCES companies(id),
    account_id   INTEGER NOT NULL,  -- the bank account: its GL account
    value_id     INTEGER,           -- and its element of the directory
    doc_date     TEXT NOT NULL
        CHECK (doc_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    number       INTEGER NOT NULL,  -- of the document it was
    direction    TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    amount       INTEGER NOT NULL CHECK (amount > 0),  -- by the bank
    reference    TEXT NOT NULL DEFAULT '',
    kind         TEXT NOT NULL DEFAULT 'other',
    party        TEXT NOT NULL DEFAULT '',  -- the other side, as the statement showed it
    memo         TEXT NOT NULL DEFAULT '',
    is_posted    INTEGER NOT NULL DEFAULT 0 CHECK (is_posted IN (0, 1)),
    is_duplicate INTEGER NOT NULL DEFAULT 0 CHECK (is_duplicate IN (0, 1)),
    payload      TEXT NOT NULL,  -- the operation as entered, JSON
    removed_at   TEXT NOT NULL,
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id),
    FOREIGN KEY (company_id, value_id) REFERENCES subconto_values(company_id, id),
    UNIQUE (company_id, id)
);
CREATE INDEX bank_operation_removals_account
    ON bank_operation_removals (company_id, account_id, doc_date);
CREATE INDEX bank_operation_removals_value ON bank_operation_removals (company_id, value_id);
CREATE INDEX bank_operation_removals_reference
    ON bank_operation_removals (company_id, reference);

CREATE TRIGGER bank_operation_removals_integers_insert BEFORE INSERT ON bank_operation_removals
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
   OR typeof(NEW.value_id) NOT IN ('integer', 'null')
   OR typeof(NEW.number) NOT IN ('integer', 'null')
   OR typeof(NEW.amount) NOT IN ('integer', 'null')
   OR typeof(NEW.is_posted) NOT IN ('integer', 'null')
   OR typeof(NEW.is_duplicate) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_removals: not an integer'); END;

CREATE TRIGGER bank_operation_removals_integers_update BEFORE UPDATE ON bank_operation_removals
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
   OR (NEW.value_id IS NOT OLD.value_id AND typeof(NEW.value_id) NOT IN ('integer', 'null'))
   OR (NEW.number IS NOT OLD.number AND typeof(NEW.number) NOT IN ('integer', 'null'))
   OR (NEW.amount IS NOT OLD.amount AND typeof(NEW.amount) NOT IN ('integer', 'null'))
   OR (NEW.is_posted IS NOT OLD.is_posted AND typeof(NEW.is_posted) NOT IN ('integer', 'null'))
   OR (NEW.is_duplicate IS NOT OLD.is_duplicate AND typeof(NEW.is_duplicate) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_removals: not an integer'); END;

CREATE TRIGGER bank_operation_removals_days_insert BEFORE INSERT ON bank_operation_removals
WHEN (NEW.doc_date IS NOT NULL AND date(NEW.doc_date) IS NOT NEW.doc_date)
BEGIN SELECT RAISE(ABORT, 'bank_operation_removals: not a day'); END;
CREATE TRIGGER bank_operation_removals_days_update BEFORE UPDATE ON bank_operation_removals
WHEN (NEW.doc_date IS NOT OLD.doc_date AND NEW.doc_date IS NOT NULL AND date(NEW.doc_date) IS NOT NEW.doc_date)
BEGIN SELECT RAISE(ABORT, 'bank_operation_removals: not a day'); END;

CREATE TRIGGER bank_operation_removals_times_insert BEFORE INSERT ON bank_operation_removals
WHEN (NEW.removed_at IS NOT NULL AND datetime(NEW.removed_at) IS NULL)
BEGIN SELECT RAISE(ABORT, 'bank_operation_removals: not a time'); END;
CREATE TRIGGER bank_operation_removals_times_update BEFORE UPDATE ON bank_operation_removals
WHEN (NEW.removed_at IS NOT OLD.removed_at AND NEW.removed_at IS NOT NULL AND datetime(NEW.removed_at) IS NULL)
BEGIN SELECT RAISE(ABORT, 'bank_operation_removals: not a time'); END;
