-- The rule of a purpose's words (D305) names the subconto as well (D306): «bolt» is 26
-- with the cost item «Taxi» — an expense account asks for its item, and the lines of
-- the rule would wait for it one by one. `value_id` — the element of a directory the
-- rule's account keeps (a cost item, the bank that lent); NULL — none: as last time.
-- The table is made again: a reference within the company is a composite key.

CREATE TABLE bank_operation_text_accounts_new (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    folded     TEXT NOT NULL CHECK (folded <> ''),
    text       TEXT NOT NULL CHECK (text <> ''),
    account_id INTEGER NOT NULL,
    value_id   INTEGER,
    PRIMARY KEY (company_id, folded),
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id),
    FOREIGN KEY (company_id, value_id) REFERENCES subconto_values(company_id, id)
);
INSERT INTO bank_operation_text_accounts_new (company_id, folded, text, account_id)
SELECT company_id, folded, text, account_id FROM bank_operation_text_accounts;
DROP TABLE bank_operation_text_accounts;
ALTER TABLE bank_operation_text_accounts_new RENAME TO bank_operation_text_accounts;

CREATE INDEX bank_operation_text_accounts_account
    ON bank_operation_text_accounts (company_id, account_id);
CREATE INDEX bank_operation_text_accounts_value
    ON bank_operation_text_accounts (company_id, value_id);

CREATE TRIGGER bank_operation_text_accounts_integers_insert
BEFORE INSERT ON bank_operation_text_accounts
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
   OR typeof(NEW.value_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_text_accounts: not an integer'); END;
CREATE TRIGGER bank_operation_text_accounts_integers_update
BEFORE UPDATE ON bank_operation_text_accounts
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
   OR (NEW.value_id IS NOT OLD.value_id AND typeof(NEW.value_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_text_accounts: not an integer'); END;
