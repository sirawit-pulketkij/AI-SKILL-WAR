/** The screens to snapshot. `needs` lists the context each route depends on. */

export const ROUTES = [
  { name: "home", title: "วันนี้", path: () => "/", needs: [], ready: "main h1, main .sheet" },
  { name: "household", title: "บ้าน", path: (c) => `/households/${c.household.id}`, needs: ["household"], ready: "main h1" },
  {
    name: "household-notice",
    title: "ประกาศของบ้าน",
    path: (c) => `/households/${c.household.id}/notices/${c.householdNoticeId}`,
    needs: ["household", "householdNotice"],
    ready: "main h1, main [role=alert]",
  },
  { name: "household-new", title: "ตั้งค่าบ้าน", path: () => "/households/new", needs: [], ready: "main h1" },
  { name: "admin", title: "แดชบอร์ดผู้ดูแล", path: () => "/admin", needs: ["admin"], ready: "main h1" },
  { name: "admin-notice-new", title: "วางประกาศ", path: () => "/admin/notices/new", needs: ["admin"], ready: "main h1" },
  { name: "admin-notice", title: "ประกาศ (ผู้ดูแล)", path: (c) => `/admin/notices/${c.noticeId}`, needs: ["admin", "notice"], ready: "main h1" },
  { name: "admin-sources", title: "แหล่งข้อมูล", path: () => "/admin/sources", needs: ["admin"], ready: "main h1" },
];

/** Which requirements a context fails to meet for a route. */
export function unmet(route, ctx) {
  const have = {
    admin: !!ctx.adminToken,
    household: !!ctx.household,
    notice: !!ctx.noticeId,
    householdNotice: !!ctx.householdNoticeId,
  };
  return route.needs.filter((n) => !have[n]);
}
