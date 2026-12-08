import asyncio
import os
import random
import sqlite3
from urllib.parse import urlencode

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
SITE_URL = os.getenv("SITE_URL", "https://testlarbor.netlify.app")
DB_PATH = os.getenv("DB_PATH", "quiz_bot.db")

SUBJECTS = [
    "Matematika", "Ona tili", "Ingliz tili", "Tarix", "Geografiya",
    "Biologiya", "Fizika", "Kimyo", "Informatika",
]
GRADES = [7, 8, 9, 10, 11]
DIFF_LABELS = {"easy": "Oson", "medium": "O‘rta", "hard": "Qiyin", "mixed": "Aralash"}

SEED_QUESTIONS = [
    (1, "mcq", "Matematika", 9, "easy", "2x + 6 = 0 tenglamaning ildizini toping.", "3|-3|6|-6", "-3"),
    (2, "tf", "Matematika", 9, "easy", "x^2 - 9 = 0 kvadrat tenglamaning ildizlari 3 va -3 dir.", "", "To‘g‘ri"),
    (3, "open", "Matematika", 9, "easy", "5x = 35 bo‘lsa, x nechaga teng? (Faqat son yozing)", "", "7"),
    (4, "mcq", "Matematika", 9, "medium", "y = x^2 - 4x + 3 parabolaning uchi qaysi nuqtada?", "(2; -1)|(-2; 1)|(1; 2)|(4; 3)", "(2; -1)"),
    (5, "mcq", "Matematika", 8, "easy", "To‘g‘ri burchakli uchburchak katetlari 5 va 12. Gipotenuzasi nechchi?", "10|13|15|17", "13"),
    (7, "open", "Matematika", 7, "easy", "12 + 18 * 2 ifodaning qiymatini toping.", "", "48"),
    (8, "mcq", "Matematika", 10, "hard", "sin(30°) qiymati nechaga teng?", "1|0.5|0|-0.5", "0.5"),
    (10, "mcq", "Fizika", 9, "easy", "Kuchning Xalqaro birliklar tizimidagi (SI) birligi nima?", "Joul (J)|Vatt (W)|Nyuton (N)|Paskal (Pa)", "Nyuton (N)"),
    (12, "open", "Fizika", 8, "easy", "Masofa s = 60 m, vaqt t = 3 s. Tezlik necha m/s? (Faqat son yozing)", "", "20"),
    (13, "mcq", "Fizika", 9, "hard", "Voltmetr zanjirga qanday ulanadi?", "Ketma-ket|Parallel|Aralash|Faqat manbaga", "Parallel"),
    (17, "mcq", "Tarix", 9, "easy", "Amir Temur davlatining poytaxti qaysi shahar bo‘lgan?", "Buxoro|Xiva|Samarqand|Toshkent", "Samarqand"),
    (19, "open", "Tarix", 9, "medium", "Mirzo Ulug‘bek Samarqandda rasadxona qurgan asr (rim raqamida, masalan: XV):", "", "XV"),
    (23, "mcq", "Geografiya", 9, "easy", "Yer yuzidagi eng katta materik qaysi?", "Afrika|Yevrosiyo|Shimoliy Amerika|Avstraliya", "Yevrosiyo"),
    (25, "mcq", "Geografiya", 7, "easy", "Dunyodagi eng chuqur ko‘l qaysi?", "Kaspiy|Baykal|Orol|Viktoriya", "Baykal"),
    (29, "mcq", "Informatika", 9, "easy", "1 bayt necha bitdan iborat?", "4 bit|8 bit|16 bit|32 bit", "8 bit"),
    (30, "tf", "Informatika", 9, "easy", "Python’da kod bloklari bo‘shliq (otstup) bilan ajratiladi.", "", "To‘g‘ri"),
    (35, "mcq", "Kimyo", 8, "easy", "Suvning kimyoviy formulasi qaysi?", "CO2|NaCl|H2O|O2", "H2O"),
    (36, "open", "Kimyo", 8, "easy", "Osh tuzining kimyoviy formulasini yozing:", "", "NaCl"),
    (41, "mcq", "Biologiya", 9, "easy", "O‘simlik hujayrasida fotosintez qayerda boradi?", "Xloroplastda|Mitoxondriyada|Ribosomada|Yadroda", "Xloroplastda"),
    (42, "tf", "Biologiya", 8, "medium", "Inson yuragi to‘rt kamerali tuzilishga ega.", "", "To‘g‘ri"),
    (47, "mcq", "Ingliz tili", 9, "easy", "Choose the plural of 'child':", "childs|children|childes|childrens", "children"),
    (48, "open", "Ingliz tili", 8, "easy", "Translate 'Kitob' into English:", "", "book"),
    (53, "mcq", "Ona tili", 9, "easy", "Gapning bosh bo‘laklari qaysilar?", "Aniqlovchi va to‘ldiruvchi|Ega va kesim|Hol va kesim|Ega va aniqlovchi", "Ega va kesim"),
    (55, "mcq", "Ona tili", 8, "easy", "Harakat va holatni bildirgan so‘z turkumi qaysi?", "Ot|Sifat|Fe’l|Ravish", "Fe’l"),
]

class Storage:
    def __init__(self, path: str):
        self.path = path
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY, qtype TEXT NOT NULL, subject TEXT NOT NULL,
                grade INTEGER NOT NULL, diff TEXT NOT NULL, qtext TEXT NOT NULL,
                options_raw TEXT NOT NULL, answer TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY, xp INTEGER NOT NULL DEFAULT 0,
                correct INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL DEFAULT 0,
                subject TEXT NOT NULL DEFAULT 'all', grade INTEGER NOT NULL DEFAULT 0,
                diff TEXT NOT NULL DEFAULT 'mixed', active_qid INTEGER
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS seen_questions (
                user_id INTEGER NOT NULL, qid INTEGER NOT NULL, PRIMARY KEY (user_id, qid)
            )
        """)
        cur.executemany("""
            INSERT OR IGNORE INTO questions (id, qtype, subject, grade, diff, qtext, options_raw, answer)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, SEED_QUESTIONS)
        self.conn.commit()

    def ensure_user(self, uid: int) -> dict:
        cur = self.conn.cursor()
        cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
        self.conn.commit()
        row = cur.execute("SELECT * FROM users WHERE user_id = ?", (uid,)).fetchone()
        return dict(row)

    def update_user(self, uid: int, **fields):
        self.ensure_user(uid)
        if not fields: return
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [uid]
        self.conn.execute(f"UPDATE users SET {cols} WHERE user_id = ?", vals)
        self.conn.commit()

    def clear_seen(self, uid: int, keep_qid: int | None = None):
        if keep_qid is not None:
            self.conn.execute("DELETE FROM seen_questions WHERE user_id = ? AND qid != ?", (uid, keep_qid))
        else:
            self.conn.execute("DELETE FROM seen_questions WHERE user_id = ?", (uid,))
        self.conn.commit()

    def mark_seen(self, uid: int, qid: int):
        self.conn.execute("INSERT OR IGNORE INTO seen_questions (user_id, qid) VALUES (?, ?)", (uid, qid))
        self.conn.commit()

    def get_question_by_id(self, qid: int | None) -> dict | None:
        if qid is None: return None
        row = self.conn.execute("SELECT * FROM questions WHERE id = ?", (qid,)).fetchone()
        return dict(row) if row else None

    def get_question_by_index(self, idx: int) -> dict:
        rows = self.conn.execute("SELECT * FROM questions ORDER BY id ASC").fetchall()
        return dict(rows[idx % len(rows)])

    def pick_next_question(self, uid: int) -> dict:
        u = self.ensure_user(uid)
        subj, grd, diff = u["subject"], u["grade"], u["diff"]
        base_sql = "SELECT * FROM questions WHERE 1=1"
        params = []
        if subj != "all": base_sql += " AND subject = ?"; params.append(subj)
        if grd != 0: base_sql += " AND grade = ?"; params.append(grd)
        if diff != "mixed": base_sql += " AND diff = ?"; params.append(diff)

        candidates = [dict(r) for r in self.conn.execute(base_sql, params).fetchall()]
        if not candidates:
            if subj != "all":
                candidates = [dict(r) for r in self.conn.execute("SELECT * FROM questions WHERE subject = ?", (subj,)).fetchall()]
            elif grd != 0:
                candidates = [dict(r) for r in self.conn.execute("SELECT * FROM questions WHERE grade = ?", (grd,)).fetchall()]
            if not candidates:
                candidates = [dict(r) for r in self.conn.execute("SELECT * FROM questions").fetchall()]

        seen_ids = {r["qid"] for r in self.conn.execute("SELECT qid FROM seen_questions WHERE user_id = ?", (uid,)).fetchall()}
        unseen = [q for q in candidates if q["id"] not in seen_ids]
        if not unseen:
            last_qid = u.get("active_qid")
            self.clear_seen(uid, keep_qid=last_qid)
            unseen = [q for q in candidates if q["id"] != last_qid] or candidates

        chosen = random.choice(unseen)
        self.mark_seen(uid, chosen["id"])
        self.update_user(uid, active_qid=chosen["id"])
        return chosen

    def record_answer(self, uid: int, is_correct: bool, xp_gain: int) -> dict:
        u = self.ensure_user(uid)
        new_total = u["total"] + 1
        new_correct = u["correct"] + (1 if is_correct else 0)
        new_xp = u["xp"] + (xp_gain if is_correct else 0)
        self.update_user(uid, total=new_total, correct=new_correct, xp=new_xp)
        return self.ensure_user(uid)

def build_tlb_map(site_url: str) -> dict:
    base = site_url.rstrip("/")
    data = {}
    for num in range(1, 513):
        code = f"TLB-{num:03d}"
        data[code] = {"code": code, "url": f"{base}/?{urlencode({'code': code, 'num': num})}"}
    return data

db = Storage(DB_PATH)
TLB_MAP = build_tlb_map(SITE_URL)
bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

def mode_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📚 Fan bo‘yicha tanlash", callback_data="pick_mode:subject")],
        [InlineKeyboardButton(text="🎓 Sinf bo‘yicha tanlash", callback_data="pick_mode:grade")],
        [InlineKeyboardButton(text="🎲 Tezkor aralash test", callback_data="quick_start")],
    ])

def subject_kb() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(SUBJECTS), 3):
        rows.append([InlineKeyboardButton(text=s, callback_data=f"set_subj:{s}") for s in SUBJECTS[i:i + 3]])
    rows.append([InlineKeyboardButton(text="Barcha fanlar", callback_data="set_subj:all")])
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_mode")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def grade_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{g}-sinf", callback_data=f"set_grade:{g}") for g in GRADES[:3]],
        [InlineKeyboardButton(text=f"{g}-sinf", callback_data=f"set_grade:{g}") for g in GRADES[3:]],
        [InlineKeyboardButton(text="Barcha sinflar", callback_data="set_grade:0")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_mode")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)

def diff_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🟢 Oson", callback_data="set_diff:easy"),
            InlineKeyboardButton(text="🟡 O‘rta", callback_data="set_diff:medium"),
            InlineKeyboardButton(text="🔴 Qiyin", callback_data="set_diff:hard"),
        ],
        [InlineKeyboardButton(text="🌈 Aralash daraja", callback_data="set_diff:mixed")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_mode")],
    ])

def question_markup(q: dict, url: str | None = None) -> InlineKeyboardMarkup:
    rows = []
    qtype, qid = q["qtype"], q["id"]
    if qtype == "mcq":
        letters = ["A", "B", "C", "D"]
        opts = [x for x in q["options_raw"].split("|") if x]
        random.shuffle(opts)
        for idx, opt in enumerate(opts):
            is_ok = "1" if opt == q["answer"] else "0"
            rows.append([InlineKeyboardButton(text=f"{letters[idx]}) {opt}", callback_data=f"mc:{qid}:{is_ok}")])
    elif qtype == "tf":
        rows.append([
            InlineKeyboardButton(text="✅ To‘g‘ri", callback_data=f"mc:{qid}:{'1' if q['answer'] == 'To‘g‘ri' else '0'}"),
            InlineKeyboardButton(text="❌ Noto‘g‘ri", callback_data=f"mc:{qid}:{'1' if q['answer'] == 'Noto‘g‘ri' else '0'}"),
        ])
    else:
        rows.append([InlineKeyboardButton(text="✍️ Javobni matn qilib yozing", callback_data="open_hint")])

    rows.append([
        InlineKeyboardButton(text="🔄 Boshqa savol", callback_data="next_q"),
        InlineKeyboardButton(text="🎯 Fan/Sinf/Daraja", callback_data="back_mode"),
    ])
    if url: rows.append([InlineKeyboardButton(text="🌐 Saytda ochish", url=url)])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def type_label(qtype: str) -> str:
    if qtype == "mcq": return "Variantli (A/B/C/D)"
    if qtype == "tf": return "To‘g‘ri / Noto‘g‘ri"
    return "Yozma javob"

async def send_question_msg(target_msg: Message, q: dict, prefix: str = "", url: str | None = None):
    diff_txt = DIFF_LABELS.get(q["diff"], q["diff"])
    t_txt = type_label(q["qtype"])
    head = f"{prefix}\n" if prefix else ""
    extra = "\n\n✍️ Javobingizni shu chatga yozib yuboring." if q["qtype"] == "open" else ""
    text = (
        f"{head}📚 <b>{q['subject']}</b> | 🎓 <b>{q['grade']}-sinf</b> | ⚡ <b>{diff_txt}</b>\n"
        f"🧩 Turi: <i>{t_txt}</i>\n\n"
        f"❓ {q['qtext']}{extra}"
    )
    try:
        await target_msg.answer(text, reply_markup=question_markup(q, url=url), parse_mode="HTML")
    except Exception as e:
        print("Savol yuborishda xato:", e)

@dp.message(CommandStart())
async def start_cmd(message: Message):
    uid = message.from_user.id
    db.ensure_user(uid)
    try:
        await message.answer(
            "👋 <b>Testlar BOR</b> botiga xush kelibsiz!\n\n"
            "Avval <b>Fan</b> yoki <b>Sinf</b>ni tanlang, keyin <b>Daraja</b>ni belgilang.\n\n"
            "Buyruqlar: /test, /daily, /stats, /subjects yoki <code>TLB-001..TLB-512</code>",
            reply_markup=mode_kb(), parse_mode="HTML",
        )
    except Exception as e: print("Start xato:", e)

@dp.message(Command("subjects"))
async def subjects_cmd(message: Message):
    try: await message.answer("📚 Fanlar: " + ", ".join(SUBJECTS))
    except Exception as e: print("Subjects xato:", e)

@dp.message(Command("stats"))
async def stats_cmd(message: Message):
    u = db.ensure_user(message.from_user.id)
    acc = round((u["correct"] / u["total"]) * 100) if u["total"] else 0
    subj_txt = "Barchasi" if u["subject"] == "all" else u["subject"]
    grd_txt = "Barchasi" if u["grade"] == 0 else f"{u['grade']}-sinf"
    diff_txt = DIFF_LABELS.get(u["diff"], u["diff"])
    try:
        await message.answer(
            f"📊 Natijangiz:\n• XP: <b>{u['xp']}</b>\n"
            f"• To‘g‘ri javoblar: <b>{u['correct']}/{u['total']}</b> ({acc}%)\n"
            f"• Tanlov: <b>{subj_txt}</b> | <b>{grd_txt}</b> | <b>{diff_txt}</b>",
            parse_mode="HTML",
        )
    except Exception as e: print("Stats xato:", e)

@dp.message(Command("test"))
async def test_cmd(message: Message):
    try: await message.answer("🎯 Test rejimini tanlang:", reply_markup=mode_kb())
    except Exception as e: print("Test menyu xato:", e)

@dp.message(Command("daily"))
async def daily_cmd(message: Message):
    uid = message.from_user.id
    db.update_user(uid, subject="all", grade=0, diff="mixed")
    q = db.pick_next_question(uid)
    await send_question_msg(message, q, prefix="🌟 Kunlik test (+25 XP)")

@dp.message(F.text.regexp(r"(?i)^TLB-(\d{3})$"))
async def tlb_cmd(message: Message):
    code = message.text.strip().upper()
    if code not in TLB_MAP:
        await message.answer("Kod TLB-001 dan TLB-512 gacha bo‘lishi kerak.")
        return
    num = int(code.split("-")[1])
    uid = message.from_user.id
    q = db.get_question_by_index(num)
    db.update_user(uid, active_qid=q["id"])
    await send_question_msg(message, q, prefix=f"🔖 Kod: <b>{code}</b>", url=TLB_MAP[code]["url"])

@dp.callback_query(F.data == "back_mode")
async def back_mode_cb(callback: CallbackQuery):
    try:
        await callback.answer()
        await callback.message.answer("🎯 Qanday tanlashni xohlaysiz?", reply_markup=mode_kb())
    except Exception as e: print("Back mode xato:", e)

@dp.callback_query(F.data == "quick_start")
async def quick_start_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    db.update_user(uid, subject="all", grade=0, diff="mixed")
    try: await callback.answer()
    except Exception: pass
    q = db.pick_next_question(uid)
    await send_question_msg(callback.message, q, prefix="🎲 Aralash test")

@dp.callback_query(F.data.startswith("pick_mode:"))
async def pick_mode_cb(callback: CallbackQuery):
    mode = callback.data.split(":", 1)[1]
    try:
        await callback.answer()
        if mode == "subject": await callback.message.answer("📚 Fanni tanlang:", reply_markup=subject_kb())
        else: await callback.message.answer("🎓 Sinfni tanlang:", reply_markup=grade_kb())
    except Exception as e: print("Pick mode xato:", e)

@dp.callback_query(F.data.startswith("set_subj:"))
async def set_subj_cb(callback: CallbackQuery):
    subj = callback.data.split(":", 1)[1]
    uid = callback.from_user.id
    db.update_user(uid, subject=subj, grade=0)
    db.clear_seen(uid)
    try:
        await callback.answer()
        label = "Barcha fanlar" if subj == "all" else subj
        await callback.message.answer(f"✅ Fan tanlandi: <b>{label}</b>\nEndi <b>Daraja</b>ni tanlang:", reply_markup=diff_kb(), parse_mode="HTML")
    except Exception as e: print("Set subj xato:", e)

@dp.callback_query(F.data.startswith("set_grade:"))
async def set_grade_cb(callback: CallbackQuery):
    grd = int(callback.data.split(":", 1)[1])
    uid = callback.from_user.id
    db.update_user(uid, grade=grd, subject="all")
    db.clear_seen(uid)
    try:
        await callback.answer()
        label = "Barcha sinflar" if grd == 0 else f"{grd}-sinf"
        await callback.message.answer(f"✅ Sinf tanlandi: <b>{label}</b>\nEndi <b>Daraja</b>ni tanlang:", reply_markup=diff_kb(), parse_mode="HTML")
    except Exception as e: print("Set grade xato:", e)

@dp.callback_query(F.data.startswith("set_diff:"))
async def set_diff_cb(callback: CallbackQuery):
    diff = callback.data.split(":", 1)[1]
    uid = callback.from_user.id
    db.update_user(uid, diff=diff)
    db.clear_seen(uid)
    try: await callback.answer()
    except Exception: pass
    q = db.pick_next_question(uid)
    await send_question_msg(callback.message, q, prefix="🚀 Test boshlandi!")

@dp.callback_query(F.data.startswith("mc:"))
async def mc_cb(callback: CallbackQuery):
    _, qid_str, ok_str = callback.data.split(":")
    qid = int(qid_str)
    is_ok = ok_str == "1"
    uid = callback.from_user.id
    q = db.get_question_by_id(qid)
    try: await callback.answer()
    except Exception: pass
    gain = 15 if (q and q["diff"] == "hard") else 10
    st = db.record_answer(uid, is_ok, gain)
    if is_ok:
        msg = f"✅ To‘g‘ri! +{gain} XP (Jami: {st['xp']} XP | {st['correct']}/{st['total']})"
    else:
        ans_txt = q["answer"] if q else ""
        msg = f"ri. To‘g‘ri javob: <b>{ans_txt}</b> (Jami: {st['xp']} XP | {st['correct']}/{st['total']})"
    try: await callback.message.answer(msg, parse_mode="HTML")
    except Exception as e: print("Javob chiqarishda xato:", e)
    next_q = db.pick_next_question(uid)
    await send_question_msg(callback.message, next_q, prefix="➡️ Keyingi savol")

@dp.callback_query(F.data == "open_hint")
async def open_hint_cb(callback: CallbackQuery):
    try: await callback.answer("Javobni pastdagi xabar maydoniga yozib yuboring!", show_alert=False)
    except Exception: pass

@dp.callback_query(F.data == "next_q")
async def next_q_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    try: await callback.answer()
    except Exception: pass
    q = db.pick_next_question(uid)
    await send_question_msg(callback.message, q, prefix="🔄 Yangi savol")

@dp.message(F.text & ~F.text.startswith("/"))
async def open_answer_handler(message: Message):
    uid = message.from_user.id
    u = db.ensure_user(uid)
    q = db.get_question_by_id(u.get("active_qid"))
    if not q or q.get("qtype") != "open": return

    user_ans = message.text.strip().lower()
    right_ans = str(q["answer"]).strip().lower()
    gain = 20 if q["diff"] == "hard" else 15
    is_ok = user_ans == right_ans
    st = db.record_answer(uid, is_ok, gain)
    if is_ok:
        reply = f"✅ To‘g‘ri! +{gain} XP (Jami: {st['xp']} XP | {st['correct']}/{st['total']})"
    else:
        reply = f"❌ Noto‘g‘ri. To‘g‘ri javob: <b>{q['answer']}</b> (Jami: {st['xp']} XP | {st['correct']}/{st['total']})"
    try: await message.answer(reply, parse_mode="HTML")
    except Exception as e: print("Yozma javob yuborishda xato:", e)
    next_q = db.pick_next_question(uid)
    await send_question_msg(message, next_q, prefix="➡️ Keyingi savol")

async def main():
    if not bot:
        print("BOT_TOKEN topilmadi!")
        return
    print("Bot ishga tushdi...")
    while True:
        try:
            await dp.start_polling(bot, polling_timeout=20)
        except Exception as e:
            print("Ulanish uzildi, 3 soniyada qayta ulanadi:", e)
            await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(main())
