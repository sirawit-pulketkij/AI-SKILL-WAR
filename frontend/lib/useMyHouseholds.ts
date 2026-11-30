"use client";

import { useEffect, useState } from "react";
import { api, ApiError, type Household } from "./api";
import { activeHousehold, myHouseholds } from "./auth";

/** Households saved on this device, verified against the API. Tokens the server no longer accepts are forgotten. */
export function useMyHouseholds() {
  const [list, setList] = useState<Household[] | null>(null);
  const [active, setActiveState] = useState<string | null>(null);

  useEffect(() => {
    const ids = myHouseholds.ids();
    Promise.all(ids.map((id) => api.household(id).catch((e) => {
      if (e instanceof ApiError && e.status === 404) myHouseholds.remove(id);
      return null;
    }))).then((rows) => {
      const ok = rows.filter((h): h is Household => h !== null);
      setList(ok);
      const saved = activeHousehold.get();
      setActiveState(ok.find((h) => h.id === saved)?.id ?? ok[0]?.id ?? null);
    });
  }, []);

  function setActive(id: string) {
    activeHousehold.set(id);
    setActiveState(id);
  }

  return { list, active, setActive };
}
