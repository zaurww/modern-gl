/** The lines loaded from outside with a tick put or taken at once — every line that can be
 * ticked, or the one of `reference`: the page does not wait for the server to show a tick
 * (2026-12-10); what the tick changes — the balances — the server says a moment later. */
type Ticked = { reference: string; ticked: boolean | null };

export const tickedRows = <R extends Ticked, T extends { rows: R[] }>(seen: T, on: boolean, reference?: string): T => ({
  ...seen,
  rows: seen.rows.map((r) => (r.ticked === null || (reference !== undefined && r.reference !== reference) ? r : { ...r, ticked: on })),
});
