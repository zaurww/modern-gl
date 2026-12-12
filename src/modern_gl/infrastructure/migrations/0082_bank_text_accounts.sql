-- What a statement's line is by the words of its purpose (D305): a line that names no
-- VÖEN and no account of the books — the interest of a loan, a card's purchase, a POS
-- terminal's rent — says what it is only there. The company answers once: «the purpose
-- has these words — the account is that»; the rule — «Hesab bağlantı kodları», the
-- bank's block. `folded` — the words as they are searched (i18n.fold: no case, ə = e),
-- `text` — as the person typed them.

CREATE TABLE bank_operation_text_accounts (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    folded     TEXT NOT NULL CHECK (folded <> ''),
    text       TEXT NOT NULL CHECK (text <> ''),
    account_id INTEGER NOT NULL,
    PRIMARY KEY (company_id, folded),
    FOREIGN KEY (company_id, account_id) REFERENCES accounts(company_id, id)
);
CREATE INDEX bank_operation_text_accounts_account
    ON bank_operation_text_accounts (company_id, account_id);

CREATE TRIGGER bank_operation_text_accounts_integers_insert
BEFORE INSERT ON bank_operation_text_accounts
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.account_id) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'bank_operation_text_accounts: not an integer'); END;
CREATE TRIGGER bank_operation_text_accounts_integers_update
BEFORE UPDATE ON bank_operation_text_accounts
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.account_id IS NOT OLD.account_id AND typeof(NEW.account_id) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'bank_operation_text_accounts: not an integer'); END;
