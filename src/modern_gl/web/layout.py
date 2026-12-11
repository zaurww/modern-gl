"""The look of every page (CSS, also for the React pages) and the few the server draws itself.
Everything from a company file goes through `esc` (or `link`) — a memo is data."""

from __future__ import annotations

from html import escape
from urllib.parse import quote, urlencode

from modern_gl import i18n

# desktop/theme/palette.py, «calm» (D249); importing it would bring Qt
# (tests/test_web.py compares)
COLORS = {
    "window": "#EEF0F2",
    "canvas": "#FFFFFF",
    "pages_border": "#DEE0E3",
    "sidebar": "#EEF0F2",
    "sidebar_selection": "#E2E5E9",
    "hairline": "#E9EBEE",
    "text": "#17191C",
    "muted": "#4F555C",
    "secondary": "#62686F",
    "accent": "#047857",
    "green": "#15803D",
    "amber": "#C98A1B",
    "red": "#BD2F2A",
    "field": "#F3F4F6",
    "header_text": "#868C93",
}

CSS = (
    ":root{"
    + "".join(f"--{name.replace('_', '-')}:{value};" for name, value in COLORS.items())
    + """}
*{box-sizing:border-box}
body{margin:0;background:var(--window);color:var(--text);font:14px/1.45 Inter,"Segoe UI",
  system-ui,sans-serif;display:flex;min-height:100vh}
#root{display:contents}
a{color:inherit;text-decoration:none}
a:hover{color:var(--accent)}
nav{width:220px;flex:none;background:var(--sidebar);padding:18px 10px}
nav .company{display:block;font-weight:600;padding:6px 10px 16px}
nav .item{display:block;padding:6px 10px;border-radius:7px;margin:1px 0}
nav .item.on{background:var(--sidebar-selection)}
nav .heading{display:block;padding:18px 10px 4px;font-size:12px;color:var(--secondary)}
nav .item:hover{color:var(--text);background:var(--sidebar-selection)}
main{flex:1;min-width:0;padding:28px 36px 48px;margin:8px 8px 8px 0;background:var(--canvas);
  border:1px solid var(--pages-border);border-radius:10px}
main:first-child{margin-left:8px}
form.card{max-width:420px;margin-bottom:28px}
form.card label{display:block;margin:14px 0 4px;color:var(--secondary)}
form.card input,form.card select{width:100%;font:inherit;color:var(--text);background:var(--field);
  border:0;border-radius:7px;padding:7px 10px}
form.card input:focus,form.card select:focus{outline:2px solid var(--accent);outline-offset:-1px;
  background:var(--canvas)}
form.card .hint{color:var(--secondary);font-size:13px;margin:4px 0 0}
form.card label.check{display:flex;align-items:center;gap:8px;color:var(--text)}
form.card label.check input{width:auto}
form.card.wide{max-width:560px}
form.card h2{font-size:15px;margin:26px 0 0}
table.bindings td.grow .hint{display:block;font-size:13px}
table.bindings td.account{min-width:300px}
table.bindings td.account button.pick{font:inherit;color:inherit;background:none;border:0;
  padding:0;text-align:left;cursor:pointer}
table.bindings td.account button.pick.hint{color:var(--secondary)}
table.bindings td.account input{width:100%;box-sizing:border-box;font:inherit}
table.bindings tr.group td .hint{font-weight:400}
form>.buttons{display:flex;gap:8px;margin-top:20px}
form.card .buttons{display:flex;gap:8px;margin-top:20px}
main.narrow>*{max-width:980px}
h1{font-size:24px;line-height:1.25;font-weight:700;margin:0}
.head{display:flex;align-items:center;gap:16px;max-width:980px}
.head h1{flex:1}
.head .actions:empty{display:none}
.head .actions{display:flex;gap:8px;align-items:center}
.primary,.plain{font:inherit;font-weight:500;border:0;border-radius:7px;padding:6px 14px;
  cursor:pointer;white-space:nowrap}
.primary{background:var(--accent);color:#fff}
a.primary:hover{color:#fff;filter:brightness(1.08)}
.plain{background:var(--field);color:var(--text)}
a.plain{text-decoration:none;display:inline-block}
.danger{font:inherit;font-weight:500;border:0;border-radius:7px;padding:6px 14px;cursor:pointer;
  background:var(--red);color:#fff}
.more{position:relative;display:inline-block}
.more .pop{position:absolute;z-index:20;right:0;top:100%;margin-top:4px;min-width:220px;padding:4px;
  background:var(--canvas);border:1px solid var(--pages-border);border-radius:8px;
  box-shadow:0 8px 24px rgba(0,0,0,.12)}
.more .item{display:block;width:100%;text-align:left;font:inherit;color:var(--text);
  background:none;border:0;border-radius:5px;padding:6px 10px;cursor:pointer}
.more .item:hover{background:var(--sidebar-selection)}
.more .ask{width:340px;padding:8px}
.more .ask p{margin:0 0 8px}
.more .ask input{width:100%;box-sizing:border-box;font:inherit;padding:5px 8px;margin-bottom:8px;
  border:1px solid var(--pages-border);border-radius:6px;background:var(--canvas);color:var(--text)}
.more .ask .buttons{display:flex;justify-content:flex-end;gap:8px}
.primary:disabled,.plain:disabled{opacity:.6;cursor:default}
.grow{flex:1}
.sub{color:var(--secondary);margin:4px 0 18px}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:12px}
.bar input,.bar select{font:inherit;color:var(--text);background:var(--field);
  border:1px solid transparent;border-radius:7px;padding:5px 9px}
.bar input:focus,.bar select:focus{outline:none;background:var(--canvas);
  border-color:var(--accent)}
.bar .step{padding:5px 11px;border-radius:7px;background:var(--field)}
.bar .search{min-width:220px}
.bar.closing{margin:12px 0 0;gap:12px}
.bar.closing label{color:var(--secondary)}
.bar.closing input{width:250px;text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.bar.closing input::placeholder{font-weight:400}
.bar.closing input[type=date]{width:auto;font-weight:400}
.bar.closing.rate input.num{width:130px}
/* how much is shown: a few positions, one on (as `segments` of the program) */
.segments{display:inline-flex;gap:2px;padding:2px;background:var(--field);border-radius:8px}
.segments button{font:inherit;color:var(--secondary);background:none;border:0;border-radius:6px;
  padding:4px 12px;cursor:pointer}
.segments button[aria-pressed=true]{background:var(--canvas);color:var(--text);font-weight:500}
.segments button:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
/* the period: one field with ‹ ›, a click — the window (D105) */
.period{position:relative;display:inline-flex;gap:4px;align-items:center}
.period button{font:inherit;color:var(--text);background:var(--field);border:0;border-radius:7px;
  padding:5px 11px;cursor:pointer}
.period button:disabled{color:var(--muted);cursor:default}
.period>.field{min-width:170px;text-align:left;font-weight:500}
.period button:hover:not(:disabled){background:var(--sidebar-selection)}
.period-window{position:absolute;top:calc(100% + 6px);left:0;z-index:20;display:grid;
  grid-template-columns:170px auto;gap:6px 20px;padding:14px;background:var(--canvas);
  border:1px solid var(--pages-border);border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.12)}
.period-window button{background:none;text-align:left}
.period-window button.on{background:var(--accent);color:#fff}
.period-window .presets{display:flex;flex-direction:column;gap:2px}
.period-window .year{display:flex;flex-direction:column;gap:6px}
.period-window .head{display:flex;align-items:center;justify-content:space-between}
.period-window .months .row{display:grid;grid-template-columns:repeat(4,64px);gap:4px}
.period-window .months button,.period-window .year>button{text-align:center}
.period-window .months .row button:last-child{color:var(--secondary)}
.period-window .months .row button.on:last-child{color:#fff}
.period-window .dates{grid-column:1/3;display:flex;gap:10px;align-items:center;
  border-top:1px solid var(--hairline);padding-top:10px}
.period-window .dates label{display:flex;gap:6px;align-items:center;color:var(--secondary)}
.period-window .dates input{font:inherit;color:var(--text);background:var(--field);border:0;
  border-radius:7px;padding:4px 8px}
.period-window .dates .primary{margin-left:auto;text-align:center;background:var(--accent);
  color:#fff}
.check{margin:0 0 12px;color:var(--secondary)}
.check.ok{color:var(--green)}
.check.bad{color:var(--red)}
.check.status{min-height:1.4em}
.wrap{overflow-x:auto}
.wrap:has(>table:not(.sheet)>thead){overflow:auto;max-height:calc(100vh - 170px)}
.wrap thead{position:sticky;top:0;z-index:2;background:var(--canvas)}
.wrap td:first-child,.wrap thead tr:first-child th:first-child{position:sticky;left:0;
  z-index:1;background:var(--canvas);box-shadow:inset -1px 0 var(--hairline)}
table.sheet td:first-child,table.sheet thead,table.sheet th:first-child{position:static}
table{border-collapse:collapse;font-variant-numeric:tabular-nums}
table.full{width:100%}
th{color:var(--header-text);font-weight:500;text-align:left;padding:4px 10px;white-space:nowrap}
th.group{text-align:center}
td{border:1px solid var(--hairline);padding:2px 10px;height:24px}
td.num,th.num{text-align:right;white-space:nowrap}
td.num{min-width:104px}
a.link{color:var(--accent)}
tr.group td{font-weight:600}
tr.sub td{color:var(--secondary)}
tr.done td{color:var(--muted)}
tr.total td{font-weight:700;height:28px;border-top:1px solid var(--text)}
.dot{color:var(--amber)}
.toggle{border:0;background:none;padding:0;margin:0 4px 0 -2px;width:18px;height:18px;
  display:inline-flex;align-items:center;justify-content:center;vertical-align:-3px;
  color:var(--header-text);cursor:pointer;border-radius:4px}
.toggle.open{color:var(--secondary)}
.toggle:hover{background:var(--field);color:var(--text)}
.toggle:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
.toggle svg{transition:transform .12s}
.toggle.open svg{transform:rotate(90deg)}
.toggle-space{display:inline-block;width:20px}
select.by{font:inherit;font-size:12px;color:var(--secondary);background:none;border:0;
  margin-left:8px;padding:0 2px;cursor:pointer;border-radius:4px}
select.by:hover{background:var(--field)}
tr.split-note td{color:var(--secondary)}
form.entry .memo{flex:0 1 420px}
form.entry .wrap{overflow:visible}
.wrap:has(>table.bindings>thead){overflow:visible;max-height:none}
table.sheet td{padding:0;vertical-align:top}
table.sheet td.n,table.sheet th.n{width:32px;text-align:center;color:var(--header-text);
  padding:3px 4px}
table.sheet input{font:inherit;color:var(--text);width:100%;min-width:90px;border:0;
  background:none;padding:3px 8px;height:26px;border-radius:0}
table.sheet input.num{text-align:right;font-variant-numeric:tabular-nums}
table.sheet input:focus{outline:2px solid var(--accent);outline-offset:-2px;
  background:var(--canvas)}
table.sheet input::placeholder{color:var(--header-text)}
form.entry .bar input.bad,table.sheet td.bad input,table.sheet .picker.bad input{
  outline:1px solid var(--red);outline-offset:-1px}
table.sheet tr.why td{padding:2px 8px 6px;color:var(--red);border:0}
.preview{margin-top:20px}
.preview h2{font-size:inherit;font-weight:600;margin:0 0 6px}
table.sheet td.sc .picker+.picker{border-top:1px dashed var(--hairline)}
table.sheet tfoot td{padding:4px 8px;border:0}
table.sheet tfoot tr.total td{border-top:1px solid var(--text)}
.picker{position:relative}
.bankline{margin-top:16px}
.bankline table.sheet{background:var(--field);border-radius:8px}
.bankline td.memo{width:28%}
.bankline td.day input{min-width:130px}
tr.open>td{padding:4px 0 12px;background:none}
.split{background:var(--field);border-radius:10px;padding:12px 14px}
.split .split-head{margin:0 0 8px}
.split table.sheet{background:var(--canvas);border-radius:8px}
.split .split-foot{margin:10px 0 0;gap:16px}
.split .note{margin-top:6px}
.split .fields{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:flex-end}
.split .fields label{display:flex;flex-direction:column;gap:4px;font-size:12px}
.split .fields label{color:var(--secondary)}
.split .fields label.grow{flex:1 1 180px}
.split .fields label.grow2{flex:2 1 260px}
.split .fields input{width:100%;font:inherit;color:var(--text);background:var(--canvas);
  border:1px solid transparent;border-radius:7px;padding:5px 9px}
.split .fields input:focus{outline:none;border-color:var(--accent)}
.split .fields input:disabled{background:none;color:var(--secondary);padding-left:0}
.split .fields input.num{text-align:right;font-variant-numeric:tabular-nums}
.split .fields input.num{width:130px}
button.remove{font:inherit;border:0;background:none;color:var(--secondary);cursor:pointer;
padding:4px 8px}
button.remove:hover{color:var(--red)}
button.add.hover{visibility:hidden;margin-left:8px}
tr:hover button.add.hover,button.add.hover:focus{visibility:visible}
tr.offer td{padding-top:0;border-top:0}
ul.choices{position:absolute;z-index:10;left:0;top:100%;min-width:260px;max-height:280px;
  overflow:auto;margin:2px 0 0;padding:4px;list-style:none;background:var(--canvas);
  border:1px solid var(--pages-border);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.12)}
ul.choices li{padding:4px 8px;border-radius:5px;cursor:pointer;white-space:nowrap}
ul.choices li.on{background:var(--sidebar-selection)}
ul.choices li.none{color:var(--secondary);cursor:default}
ul.choices li .detail{margin-left:24px;color:var(--secondary);font-variant-numeric:tabular-nums}
table.sheet td.inv ul.choices{left:auto;right:0}
ul.choices li.new{color:var(--accent);border-top:1px solid var(--hairline);margin-top:2px}
button.remove{border:0;background:none;color:var(--header-text);font-size:16px;cursor:pointer;
  width:24px;height:26px}
button.remove:hover:not(:disabled){color:var(--red)}
button.remove:disabled{visibility:hidden}
button.add{font:inherit;border:0;background:none;color:var(--accent);cursor:pointer;padding:0}
button.choice{font:inherit;color:inherit;border:0;background:none;cursor:pointer;padding:0;
  text-align:left;border-bottom:1px dashed var(--hairline)}
button.choice:hover:not(:disabled){color:var(--accent);border-bottom-color:var(--accent)}
select.kind{font:inherit;color:inherit;border:0;border-bottom:1px dashed var(--hairline);
  background:none;padding:0;cursor:pointer}
select.kind:hover:not(:disabled){color:var(--accent);border-bottom-color:var(--accent)}
.empty{color:var(--secondary);padding:48px 0;text-align:center}
tr.group td{font-weight:600;padding-top:18px;border-bottom:1px solid var(--hairline)}
td.where{color:var(--secondary);white-space:nowrap}
.where{color:var(--secondary)}
table.list{border-collapse:separate;border-spacing:0}
table.list th{border-bottom:1px solid var(--hairline);padding:6px 10px}
table.list td{border:0;border-bottom:1px solid var(--hairline);height:37px;padding:8px 10px;
  line-height:20px}
.wrap table.list td:first-child,
.wrap table.list thead tr:first-child th:first-child{position:static;box-shadow:none;
  background:none}
table.list tr.group td{padding-top:22px}
table.list td,td.day,td.state{white-space:nowrap}
table.list td.grow{white-space:normal;width:100%}
table.list tbody tr:not(.group):hover td{background:var(--field)}
/* lines loaded from outside: the name and what a line waits for take the lines they need,
   nothing runs past the edge */
table.rows td:not(.day):not(.num):not(.tick){white-space:normal}
table.rows td.grow{min-width:160px;width:auto}
table.rows td .under{display:block;color:var(--secondary);font-size:12px;line-height:16px}
table.rows td.quiet{color:var(--secondary)}
.tone a.link{color:inherit}
table.rows td.state{min-width:130px}
table.rows td.num,table.rows th.num{min-width:84px}
/* the portal's operations by counterparty (D290) */
td .opens{display:flex;align-items:flex-start;gap:2px}
td .opens .toggle{margin-top:1px;flex:none}
table.review td{vertical-align:top}
table.review td.grow{min-width:260px}
main.narrow>div:has(>.wrap>table.review){max-width:1200px}
/* the same lines one by one: as wide as by counterparty — the page does not jump between
   the two (2026-12-11); an account's list opens leftwards in the last column */
main.narrow>.wrap:has(>table.rows){max-width:1200px}
table.review td.where ul.choices{left:auto;right:0}
.wrap:has(>table.rows ul.choices){padding-bottom:290px}  /* room for the list at the last row */
table.review .under.tone button.add{margin-left:8px}
table.rows td .under.tone{font-size:13px;line-height:18px}
table.rows td .under.amber{color:var(--amber)}
tr.operation td{color:var(--secondary)}
tr.operation td:nth-child(2){padding-left:34px}
table.list tfoot td{font-weight:600;border-bottom:0}
table.rows select.kind{width:170px;text-overflow:ellipsis}
table.review select.kind{width:230px}
/* a draft's line in a statement answers as a load's row does: the same list, the same width */
td.where select.kind{width:170px;text-overflow:ellipsis}
td.where button.choice,td.where button.add{white-space:nowrap}
.tone.green{color:var(--green)}
.tone.done{color:var(--secondary)}
.tone.amber{color:var(--amber)}
.tone.red{color:var(--red)}
tr.draft td{color:var(--secondary)}
/* a draft waits for an answer: why — amber, the answers — on its line */
td .waits{display:flex;flex-wrap:wrap;gap:2px 16px;align-items:baseline;font-size:13px}
/* what a line offers under the mouse, at the right of its text: the table ends with numbers */
td .acts{float:right;margin-left:12px}
td .acts button.add{visibility:hidden}
td .acts button.add+button.add{margin-left:12px}
tr:hover td .acts button.add,td .acts button.add:focus{visibility:visible}
tr.removed td .acts{text-decoration:none}
tr.new td:first-child{box-shadow:inset 3px 0 0 var(--amber)}
.strip{display:inline-block;width:3px;height:14px;background:var(--amber);vertical-align:-2px;
  margin-right:8px}
.hint{color:var(--secondary)}
.neighbours{display:flex;gap:6px}
.neighbours .off{opacity:.4;cursor:default}
div.list a{display:block;padding:9px 12px;border-bottom:1px solid var(--hairline)}
.note{color:var(--secondary);margin-top:12px}
.bar .note{margin:0}
.note strong{color:var(--text)}
.note.causes{display:flex;flex-wrap:wrap;gap:2px 20px;margin-top:4px}
.hint strong{color:var(--text);font-weight:600}
.note.cause p{margin:0 0 4px}.note.cause .iban{display:flex;gap:12px;align-items:baseline}
.note.cause .iban strong{font-weight:500;font-variant-numeric:tabular-nums}
.drop{display:block;border:1.5px dashed var(--header-text);border-radius:10px;padding:56px 24px;
text-align:center;color:var(--secondary);cursor:pointer}
.drop:hover,.drop.on{border-color:var(--accent);color:var(--text)}
.drop input{display:none}
.files{flex:1}
.files .file{display:flex;align-items:center;gap:16px;padding:2px 0}
.files .file span{color:var(--secondary)}
.files select{font:inherit;color:var(--text);background:var(--field);border:0;border-radius:6px;
padding:5px 8px}
td.tick,th.tick{width:24px}
td.tick input,th.tick input{margin:0;vertical-align:middle}
/* the marked lines of a table (D285): «Отмечено: N» opens to the right, asks in its panel */
.more.left .pop{left:0;right:auto}
.more.left .item{white-space:nowrap}
.more .ask select{width:100%;font:inherit;color:var(--text);background:var(--canvas);
  border:1px solid var(--pages-border);border-radius:6px;padding:5px 8px;margin-bottom:8px}
.more .ask .hint{font-size:13px}
.more .ask input:focus,.more .ask select:focus{outline:2px solid var(--accent);outline-offset:-1px}
.more .ask .plan p{margin:0 0 2px}
.more .ask .plan{margin-bottom:8px}
.more .ask .plan .part{display:flex;justify-content:space-between;padding-left:14px;
  font-variant-numeric:tabular-nums}
.said{white-space:pre-line}
.said .add{margin-left:12px}
/* a line of the bank deleted (D243): crossed out, red — money missing; a duplicate is quiet */
tr.removed td{color:var(--red);text-decoration:line-through}
tr.removed.dup td{color:var(--muted)}
tr.removed td.tick{text-decoration:none}
tr.removed .state{display:inline-block;text-decoration:none}
@media(max-width:720px){body{display:block}nav{width:auto;border-right:0;
  border-bottom:1px solid var(--hairline);padding:10px}nav .item{display:inline-block}
  nav .company{padding-bottom:6px}main{padding:18px 16px 32px;margin:0;border:0;
  border-radius:0}}
"""
)


def esc(text: object) -> str:
    return escape(str(text), quote=True)


def link(href: str, text: object, css: str = "") -> str:
    style = f' class="{css}"' if css else ""
    return f'<a href="{esc(href)}"{style}>{esc(text)}</a>'


def company_path(company: str, page_name: str, **query: object) -> str:
    """The address of a company's page; a name goes as one path segment."""
    tail = "?" + urlencode(query) if query else ""
    return f"/c/{quote(company, safe='')}/{page_name}{tail}"


def page(title: str, subtitle: str, body: str) -> str:
    return (
        f'<!doctype html><html lang="{esc(i18n.language())}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{esc(title)}</title><link rel="stylesheet" href="/style.css"></head><body>'
        f"<main><h1>{esc(title)}</h1>"
        f'<p class="sub">{esc(subtitle)}</p>{body}</main>'
        "</body></html>"
    )
