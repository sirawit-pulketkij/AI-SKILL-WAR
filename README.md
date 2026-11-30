# ปฏิทินเมือง กรุงเทพ (Bangkok City Calendar)

AI อ่านประกาศของหน่วยงานกรุงเทพฯ (น้ำไม่ไหล ไฟดับ ปิดถนน ฝุ่น PM2.5) หาว่า **บ้านไหน** ได้รับผลกระทบจริง แล้ววาง **สิ่งที่บ้านนั้นต้องทำ** ลงปฏิทินของคนในบ้าน บ้านที่ไม่โดนจะไม่ได้รับอะไรเลย

Tracks: Civic & Public Service Access · Urban Living & Environment · Smart Mobility (ปิดถนนบนเส้นทางประจำ)

- **แผนวันแข่ง 30 พ.ย. (อ่านก่อน): [docs/COMPETITION_DAY.md](docs/COMPETITION_DAY.md)** · ชุดสำหรับ Kiro: [kiro-kit/](kiro-kit/README.md)
- คู่มือใช้งานและค่าที่ต้องตั้ง: [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- Design system: [DESIGN.md](DESIGN.md) · Product context: [PRODUCT.md](PRODUCT.md)

## AI pipeline

ประกาศ 1 ฉบับวิ่งผ่าน 8 ขั้น ทุกขั้นบันทึก trace ที่ดูได้ในหน้าเว็บ (`GET /api/notices/{id}`)

| # | ขั้น | ใคร | ทำอะไร |
|---|---|---|---|
| 1 | clean | โค้ด | ตัด HTML/PDF, แปลงเลขไทย, รวมช่องว่าง |
| 2 | classify | AI | เป็นประกาศไหม หมวดอะไร อยู่ในกรุงเทพฯ ไหม (ไม่ใช่ = ปฏิเสธอย่างสุภาพ) |
| 3 | extract | AI | ดึงช่วงเวลาและพื้นที่เป็น JSON ตาม schema พร้อม `evidence` ที่คัดลอกจากประกาศ |
| 4 | guard | โค้ด | ทุก evidence ต้องอยู่ในต้นฉบับตรงตัว, แก้วันที่/เวลาด้วย parser ภาษาไทยเมื่อ AI อ่านผิด (เช่น ปี พ.ศ.) |
| 5 | ground | AI + เครื่องมือ | agent เรียกเครื่องมือ OSM (`lookup_road`, `lookup_soi_junction`, `search_place`, `submit_segment`…) โค้ดวัดความยาว/ตรวจเขต แล้ว **ปฏิเสธคำตอบที่ไม่สมเหตุผล** ให้ AI แก้ตัวเอง |
| 6 | match | โค้ด | ตัดสินว่าใครโดน: เลขซอยในช่วง + ฝั่งคี่/คู่, ระยะบ้านถึงแนวประกาศ, ถนนในเส้นทางเดินทาง × ช่วงเวลา |
| 7 | advise | AI | เขียนแผนเฉพาะบ้านจาก profile (ทารก ผู้ใช้เครื่องออกซิเจน คอนโดชั้นสูง ฯลฯ) ตัวเลขลิตร/ชั่วโมงมาจากโค้ด; ถ้าแผนขาดเรื่องสำคัญ (เช่น ไฟดับแต่ไม่พูดถึงเครื่องออกซิเจน) โค้ดตรวจเจอและสั่งเขียนใหม่ |
| 8 | calendar | โค้ด | แปลงเป็นนัด: แถบทั้งวัน (ว่าง ไม่บล็อกเวลา) เตือน 20:00 คืนก่อน + นัดเตรียมตัวรายข้อ → Google Calendar API และ `.ics` |

LLM หลักคือ Gemini, ตัวสำรองคือ model/provider ที่สองที่เรียกจริง ถ้าล่มทั้งคู่ ระบบแสดง “ระบบอ่านประกาศนี้ไม่สำเร็จ” พร้อมประกาศต้นฉบับ ไม่มีคำตอบสำเร็จรูป

## Run

```bash
cp .env.example .env            # ใส่ GEMINI_API_KEY
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000
# อีกหน้าต่าง
cd frontend && npm install && npm run dev      # http://localhost:3000
```

รายละเอียด, Google Calendar, tunnel สำหรับมือถือ: [docs/USER_GUIDE.md](docs/USER_GUIDE.md)

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q
```

Fake LLM provider ใช้เฉพาะใน test และ config ปฏิเสธการเริ่มระบบถ้าเลือก fake ตอน `APP_ENV=production`

## Data disclosure

- **ไม่มีข้อมูลตัวอย่างหรือข้อมูลที่เตรียมไว้ล่วงหน้า**: ประกาศมาจากแหล่งจริงที่ซิงค์สด (Air4Thai, กปน. GIS 1125, กฟน., Longdo Traffic) หรือที่ผู้ดูแลวางเอง บ้านทุกหลังสมัครสดผ่านฟอร์ม
- **ผลจาก AI ทุกขั้นรันสด** ไม่มีการ hardcode, cache หรือ replay คำตอบของ AI
- **Static reference**: ถนน/ซอย/เขตจาก OpenStreetMap (ODbL) และรายชื่อ 50 เขต — ที่มาและวันที่ดาวน์โหลดอยู่ใน [data/README.md](data/README.md)
