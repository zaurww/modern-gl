/** The form asks the server whether it would post — after a pause in typing, the last
 * question only. Nothing is decided here: the server posts and rolls back (`dry_run`). */
import { useEffect, useState } from "react";
import { checkDocument, type Check } from "./api.ts";

const PAUSE = 400; // ms: a check per pause, not per key

export function useCheck(company: string, body: object | null): Check | null {
  const [check, setCheck] = useState<Check | null>(null);
  const key = body === null ? "" : JSON.stringify(body);
  useEffect(() => {
    if (!key) {
      setCheck(null);
      return;
    }
    const request = new AbortController();
    const timer = setTimeout(() => {
      checkDocument(company, JSON.parse(key), request.signal).then(setCheck, () => undefined);
    }, PAUSE);
    return () => {
      clearTimeout(timer);
      request.abort();
    };
  }, [company, key]);
  return check;
}
