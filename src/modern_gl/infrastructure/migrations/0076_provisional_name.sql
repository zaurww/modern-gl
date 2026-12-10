-- A counterparty's name only guessed from a source that is not official (D-new-party-names):
-- a bank's file named it. The tax portal's name (e-qaimə, ƏDV DH) replaces it by itself,
-- whatever came first; a person's rename keeps the name.
ALTER TABLE subconto_values ADD COLUMN name_provisional INTEGER NOT NULL DEFAULT 0
    CHECK (name_provisional IN (0, 1));

DROP TRIGGER subconto_values_integers_insert;
DROP TRIGGER subconto_values_integers_update;

CREATE TRIGGER subconto_values_integers_insert BEFORE INSERT ON subconto_values
WHEN typeof(NEW.company_id) NOT IN ('integer', 'null')
   OR typeof(NEW.kind_id) NOT IN ('integer', 'null')
   OR typeof(NEW.active) NOT IN ('integer', 'null')
   OR typeof(NEW.currency_id) NOT IN ('integer', 'null')
   OR typeof(NEW.owner_id) NOT IN ('integer', 'null')
   OR typeof(NEW.nonresident) NOT IN ('integer', 'null')
   OR typeof(NEW.parent_id) NOT IN ('integer', 'null')
   OR typeof(NEW.is_group) NOT IN ('integer', 'null')
   OR typeof(NEW.name_provisional) NOT IN ('integer', 'null')
BEGIN SELECT RAISE(ABORT, 'subconto_values: not an integer'); END;

CREATE TRIGGER subconto_values_integers_update BEFORE UPDATE ON subconto_values
WHEN (NEW.company_id IS NOT OLD.company_id AND typeof(NEW.company_id) NOT IN ('integer', 'null'))
   OR (NEW.kind_id IS NOT OLD.kind_id AND typeof(NEW.kind_id) NOT IN ('integer', 'null'))
   OR (NEW.active IS NOT OLD.active AND typeof(NEW.active) NOT IN ('integer', 'null'))
   OR (NEW.currency_id IS NOT OLD.currency_id AND typeof(NEW.currency_id) NOT IN ('integer', 'null'))
   OR (NEW.owner_id IS NOT OLD.owner_id AND typeof(NEW.owner_id) NOT IN ('integer', 'null'))
   OR (NEW.nonresident IS NOT OLD.nonresident AND typeof(NEW.nonresident) NOT IN ('integer', 'null'))
   OR (NEW.parent_id IS NOT OLD.parent_id AND typeof(NEW.parent_id) NOT IN ('integer', 'null'))
   OR (NEW.is_group IS NOT OLD.is_group AND typeof(NEW.is_group) NOT IN ('integer', 'null'))
   OR (NEW.name_provisional IS NOT OLD.name_provisional
       AND typeof(NEW.name_provisional) NOT IN ('integer', 'null'))
BEGIN SELECT RAISE(ABORT, 'subconto_values: not an integer'); END;
