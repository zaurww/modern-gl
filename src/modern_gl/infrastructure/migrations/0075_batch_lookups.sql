-- What a warehouse posting looks up by a line (audit 2026-12-08): the later expenses of the
-- batch a sale took (a return's cost, the gross profit) and what a line took of receipts
-- (goods back under their sale, a receipt whose goods came back). Without these SQLite
-- read every row of the company for each line.
CREATE INDEX landed_cost_expense_allocations_issue
    ON landed_cost_expense_allocations (company_id, issue_line_id);
CREATE INDEX stock_consumptions_issue ON stock_consumptions (company_id, issue_line_id);
