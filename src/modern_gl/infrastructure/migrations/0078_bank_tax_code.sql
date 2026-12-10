-- The tax a bank operation paid to the budget (D282): the budget classification code as the
-- statement says it («114117» — ƏDV of other legal persons, «114114» — ƏDV of a
-- non-resident…); '' — not a tax, or not said. The portal's ƏDV deposit names it on each
-- payment to the budget: the kind the user gives a tax, and «as last time», go by it.

ALTER TABLE bank_operations ADD COLUMN tax_code TEXT NOT NULL DEFAULT '';
CREATE INDEX bank_operations_tax_code ON bank_operations (company_id, tax_code);
