/** Credentials kept in the browser. Admin token lives only for the tab session; household tokens persist on this device. */

const ADMIN_KEY = "citycal.admin";
const HOUSEHOLDS_KEY = "citycal.households";
const ACTIVE_KEY = "activeHousehold";

function safe<T>(fn: () => T, fallback: T): T {
  try { return fn(); } catch { return fallback; }
}

export const adminToken = {
  get: () => safe(() => sessionStorage.getItem(ADMIN_KEY), null),
  set: (t: string) => safe(() => sessionStorage.setItem(ADMIN_KEY, t), undefined),
  clear: () => safe(() => sessionStorage.removeItem(ADMIN_KEY), undefined),
};

export interface SavedHousehold { token: string; name: string }

function readAll(): Record<string, SavedHousehold> {
  return safe(() => JSON.parse(localStorage.getItem(HOUSEHOLDS_KEY) ?? "{}") as Record<string, SavedHousehold>, {});
}

export const myHouseholds = {
  all: readAll,
  ids: () => Object.keys(readAll()),
  token: (id: string) => readAll()[id]?.token ?? null,
  save: (id: string, token: string, name: string) =>
    safe(() => localStorage.setItem(HOUSEHOLDS_KEY, JSON.stringify({ ...readAll(), [id]: { token, name } })), undefined),
  remove: (id: string) => {
    const all = readAll();
    delete all[id];
    safe(() => localStorage.setItem(HOUSEHOLDS_KEY, JSON.stringify(all)), undefined);
    if (activeHousehold.get() === id) activeHousehold.clear();
  },
};

export const activeHousehold = {
  get: () => safe(() => localStorage.getItem(ACTIVE_KEY), null),
  set: (id: string) => safe(() => localStorage.setItem(ACTIVE_KEY, id), undefined),
  clear: () => safe(() => localStorage.removeItem(ACTIVE_KEY), undefined),
};

/** A link that opens this household on another device. The token rides in the #fragment, which browsers never send to the server. */
export function openLink(id: string, token: string): string {
  return `${window.location.origin}/households/open#${id}.${token}`;
}
