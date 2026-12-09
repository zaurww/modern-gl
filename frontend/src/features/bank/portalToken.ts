/** The portal's sign-in, handed by the user's E-Taxes Reporter extension (etaxes-ext,
 * D272): the page asks for the token of the company's VÖEN, the extension's content script
 * reads it from the portal's open tab and answers — the token only when the portal is
 * signed in for that firm. It travels with the one request that needs it and is never kept. */

const ASK = "modern-gl:portal-token";
const REPLY = "modern-gl:portal-token:reply";
const MARK = "etaxesReporter"; // the extension marks the page it serves: data-etaxes-reporter

export type SignIn =
  | { token: string }
  | { other: { name: string; tin: string } } // signed in for another firm
  | { none: true } // the portal is not open, or not signed in
  | { noExtension: true };

type Reply = { type: string; id: string; token?: string; tin?: string; name?: string };

/** The extension is there: its content script marked the page. */
export const hasExtension = () => MARK in document.documentElement.dataset;

export function portalToken(tin: string, wait = 6000): Promise<SignIn> {
  if (!hasExtension()) return Promise.resolve({ noExtension: true });
  const id = crypto.randomUUID();
  return new Promise((resolve) => {
    const done = (answer: SignIn) => {
      window.removeEventListener("message", heard);
      clearTimeout(timer);
      resolve(answer);
    };
    const heard = (e: MessageEvent<Reply>) => {
      if (e.source !== window || e.data?.type !== REPLY || e.data.id !== id) return;
      const { token, tin: theirs = "", name = "" } = e.data;
      if (token) done({ token });
      else if (theirs) done({ other: { name, tin: theirs } });
      else done({ none: true });
    };
    const timer = setTimeout(() => done({ none: true }), wait);
    window.addEventListener("message", heard);
    window.postMessage({ type: ASK, id, tin }, location.origin);
  });
}
