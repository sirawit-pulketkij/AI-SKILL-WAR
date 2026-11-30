export const TH_DAYS = ["อาทิตย์", "จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์"];
export const TH_DAYS_SHORT = ["อา.", "จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส."];
export const TH_MONTHS = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"];
export const TH_MONTHS_SHORT = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."];
export const DAY_COLOR_VARS = ["--day-sun", "--day-mon", "--day-tue", "--day-wed", "--day-thu", "--day-fri", "--day-sat"];

const TZ = "Asia/Bangkok";

/** Wall-clock parts in Bangkok regardless of the viewer's timezone. */
export function bkk(d: Date | string) {
  const date = typeof d === "string" ? new Date(d.length === 10 ? `${d}T00:00:00+07:00` : d) : d;
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", { timeZone: TZ, year: "numeric", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", weekday: "short", hourCycle: "h23" })
      .formatToParts(date).map((p) => [p.type, p.value]),
  );
  const wd = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(parts.weekday);
  return { year: +parts.year, month: +parts.month - 1, day: +parts.day, hour: parts.hour, minute: parts.minute, weekday: wd, be: +parts.year + 543 };
}

export const dayColor = (weekday: number) => `var(${DAY_COLOR_VARS[weekday]})`;
export const hhmm = (d: string) => { const p = bkk(d); return `${p.hour}:${p.minute}`; };
export const shortDate = (d: string) => { const p = bkk(d); return `${TH_DAYS_SHORT[p.weekday]} ${p.day} ${TH_MONTHS_SHORT[p.month]}`; };
export const dateKey = (d: string) => { const p = bkk(d); return `${p.year}-${String(p.month + 1).padStart(2, "0")}-${String(p.day).padStart(2, "0")}`; };

export const CATEGORY_TH: Record<string, string> = { water: "น้ำประปา", power: "ไฟฟ้า", road: "ถนน", pm25: "ฝุ่น PM2.5", other: "ประกาศ" };
export const LEVEL_TH: Record<string, string> = { high: "กระทบสูง", medium: "อาจกระทบ", low: "อาจกระทบเล็กน้อย", none: "ไม่กระทบ" };
export const HOUSING_TH: Record<string, string> = { house: "บ้านเดี่ยว", townhouse: "ทาวน์เฮาส์", shophouse: "ตึกแถว", condo_low: "คอนโดไม่เกิน 8 ชั้น", condo_high: "คอนโดสูง", dorm: "หอพัก / ห้องเช่า" };
export const WORK_TH: Record<string, string> = { office: "เข้าออฟฟิศ", wfh: "ทำงานที่บ้าน", hybrid: "สลับบ้าน/ออฟฟิศ", shift_night: "ทำงานกะดึก", shop_at_home: "ค้าขายที่บ้าน", student: "นักเรียน/นักศึกษา", retired: "เกษียณ / อยู่บ้าน" };
export const COMMUTE_TH: Record<string, string> = { walk: "เดิน", bts: "BTS", mrt: "MRT", arl: "Airport Link", bus: "รถเมล์", boat: "เรือ", car: "รถยนต์", motorcycle: "มอเตอร์ไซค์", taxi: "แท็กซี่/แอป", bicycle: "จักรยาน" };
