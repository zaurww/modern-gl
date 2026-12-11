/** «Отмечено: N» over the counterparties of a load (D290): one action for all the marked —
 * the kind, the account (each asks in the menu's own panel), all right, leave out. */
import { useState, type ReactNode } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { More } from "../../shared/ui/More.tsx";
import { Picker } from "../../shared/ui/Picker.tsx";
import type { LineAccount } from "./api.ts";
import type { Folder, ReviewGroup, Reviewed } from "./reviewApi.ts";

type Props = {
  labels: Answer["labels"];
  groups: ReviewGroup[]; // the marked
  kinds: NonNullable<Reviewed["kinds"]>;
  loadAccounts: (q: string, signal: AbortSignal) => Promise<LineAccount[]>;
  onKind: (kind: string) => void;
  onAccount: (account: number) => void;
  folders: Folder[];
  onFolder?: (group: number | string) => void; // none — the page does not offer folders
  onConfirm: () => void;
  onLeave: (out: boolean) => void;
};

function Ask({ labels, n, apply, close, children }: {
  labels: Answer["labels"]; n: number; apply: (() => void) | null; close: () => void; children: ReactNode;
}) {
  const submit = () => {
    if (!apply) return;
    apply();
    close();
  };
  return (
    <form className="ask" onSubmit={(e) => (e.preventDefault(), submit())}>
      {children}
      <p className="hint">{labels.reviewMarkedHint.replace("{n}", String(n))}</p>
      <div className="buttons">
        <button type="button" className="plain" onClick={close}>{labels.cancel}</button>
        <button type="submit" className="primary" data-apply disabled={!apply}>{labels.apply}</button>
      </div>
    </form>
  );
}

function KindAsk({ labels, groups, kinds, onKind, close }: Props & { close: () => void }) {
  const [kind, setKind] = useState("");
  const ways = [...new Set(groups.map((g) => g.direction))];
  const offered = ways.length === 1 ? kinds[ways[0]] : kinds.any; // both ways: by the role, not the way
  return (
    <Ask labels={labels} n={groups.length} close={close} apply={kind ? () => onKind(kind) : null}>
      <select autoFocus aria-label={labels.kind} value={kind} onChange={(e) => setKind(e.target.value)}>
        <option value="">{labels.chooseKind}</option>
        {offered.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
      </select>
    </Ask>
  );
}

function AccountAsk({ labels, groups, loadAccounts, onAccount, close }: Props & { close: () => void }) {
  const [account, setAccount] = useState<LineAccount | null>(null);
  return (
    <Ask labels={labels} n={groups.length} close={close} apply={account ? () => onAccount(account.account) : null}>
      <Picker<LineAccount> value={account} shown={(a) => a.label} detail={(a) => a.group} label={labels.account}
        placeholder={labels.lineAccount} nothing={labels.noMatches} onPick={setAccount}
        onDone={() => requestAnimationFrame(() => document.querySelector<HTMLElement>(".more [data-apply]")?.focus())}
        load={async (q, signal) => (await loadAccounts(q, signal)).filter((a) => a.bank === null)} />
    </Ask>
  );
}

/** The folder of the marked counterparties: one of the directory's, or a new one by name. */
function FolderAsk({ labels, groups, folders, onFolder, close }: Props & { close: () => void }) {
  const [chosen, setChosen] = useState(folders.length ? "" : "new");
  const [name, setName] = useState("");
  const group = chosen === "new" ? name.trim() : chosen ? Number(chosen) : "";
  return (
    <Ask labels={labels} n={groups.length} close={close} apply={group !== "" && onFolder ? () => onFolder(group) : null}>
      {folders.length > 0 && (
        <select autoFocus aria-label={labels.markedFolderAsk} value={chosen} onChange={(e) => setChosen(e.target.value)}>
          <option value="">{labels.chooseFolder}</option>
          {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          <option value="new">{labels.newFolder}</option>
        </select>
      )}
      {chosen === "new" && (
        <input autoFocus aria-label={labels.folderName} placeholder={labels.folderName} value={name}
          onChange={(e) => setName(e.target.value)} />
      )}
      <p className="hint">{labels.folderHint}</p>
    </Ask>
  );
}

export function ReviewMarked(props: Props) {
  const { labels } = props;
  const said = labels.markedCount.replace("{n}", String(props.groups.length));
  return (
    <More label={said} text={said} items={[
      { label: labels.markedKindAsk, ask: (close) => <KindAsk {...props} close={close} /> },
      { label: labels.markedAccountAsk, ask: (close) => <AccountAsk {...props} close={close} /> },
      ...(props.onFolder ? [{ label: labels.markedFolderAsk, ask: (close: () => void) => <FolderAsk {...props} close={close} /> }] : []),
      { label: labels.allRight, run: props.onConfirm },
      { label: labels.leaveOut, run: () => props.onLeave(true) },
      { label: labels.takeBack, run: () => props.onLeave(false) },
    ]} />
  );
}
