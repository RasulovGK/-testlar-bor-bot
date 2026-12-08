import asyncio
import json
import os
import random
import sqlite3
from pathlib import Path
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
SITE_URL = os.getenv("SITE_URL", "https://testlar-bor.uz")
DB_PATH = os.getenv("DB_PATH", "quiz_bot_v2.db")
QUESTIONS_FILE = Path(os.getenv("QUESTIONS_FILE", Path(__file__).resolve().parent / "questions.json"))

SUBJECTS = [
    "Matematika",
    "Ona tili",
    "Ingliz tili",
    "Biologiya",
    "Fizika",
    "Kimyo",
    "Informatika",
    "Tarix",
    "Geografiya",
]

GRADES = [7, 8, 9, 10, 11]
DIFF_LABELS = {"easy": "Oson", "medium": "O'rta", "hard": "Qiyin"}

DEFAULT_QUESTIONS = [
    (
        "mcq",
        "Matematika",
        9,
        "Oson",
        "2x + 6 = 14 tenglamaning ildizini toping.",
        "A) 3|B) 4|C) 5|D) 6",
        "B",
    ),
    (
        "mcq",
        "Matematika",
        9,
        "O'rta",
        "y = x^2 - 4x + 3 parabolaning uchi qaysi nuqtada?",
        "A) (2; -1)|B) (-2; 1)|C) (1; 2)|D) (4; 3)",
        "A",
    ),
]


def load_questions_from_json(file_path: Path = QUESTIONS_FILE) -> list[tuple]:
    if not file_path.exists():
        return DEFAULT_QUESTIONS

    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        return DEFAULT_QUESTIONS

    loaded = []
    for item in data:
        if not isinstance(item, dict):
            continue
        q_type = str(item.get("type", "mcq")).strip()
        subject = str(item.get("subject", "Matematika")).strip()
        grade = int(item.get("grade", 9))
        difficulty = str(item.get("difficulty", "Oson")).strip()
        question = str(item.get("question", "")).strip()
        options = str(item.get("options", "")).strip()
        answer = str(item.get("answer", "")).strip()

        if question and answer:
            loaded.append((q_type, subject, grade, difficulty, question, options, answer))

    return loaded if loaded else DEFAULT_QUESTIONS


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            q_type TEXT NOT NULL,
            subject TEXT NOT NULL,
            grade INTEGER NOT NULL,
            difficulty TEXT NOT NULL,
            question TEXT NOT NULL UNIQUE,
            options TEXT NOT NULL,
            answer TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS user_state (
            user_id INTEGER PRIMARY KEY,
            subject TEXT,
            grade INTEGER,
            difficulty TEXT,
            current_question_id INTEGER,
            score INTEGER DEFAULT 0,
            total_answered INTEGER DEFAULT 0,
            streak INTEGER DEFAULT 0
        )
        """
    )

    questions = load_questions_from_json()
    for q in questions:
        cur.execute(
            """
            INSERT OR IGNORE INTO questions
            (q_type, subject, grade, difficulty, question, options, answer)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            q,
        )

    conn.commit()
    conn.close()


def ensure_user(user_id: int) -> sqlite3.Row:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM user_state WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    if not row:
        cur.execute("INSERT INTO user_state (user_id) VALUES (?)", (user_id,))
        conn.commit()
        cur.execute("SELECT * FROM user_state WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
    conn.close()
    return row


def update_user_state(user_id: int, **kwargs) -> None:
    if not kwargs:
        return
    ensure_user(user_id)
    fields = ", ".join(f"{k} = ?" for k in kwargs)
    values = list(kwargs.values()) + [user_id]
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"UPDATE user_state SET {fields} WHERE user_id = ?", values)
    conn.commit()
    conn.close()


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Fan bo'yicha tanlash", callback_data="menu:subject")],
            [InlineKeyboardButton(text="Sinf bo'yicha tanlash", callback_data="menu:grade")],
            [InlineKeyboardButton(text="Tezkor aralash test", callback_data="quick_test")],
        ]
    )


def subjects_kb() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(SUBJECTS), 3):
        row = [
            InlineKeyboardButton(text=subj, callback_data=f"subj:{subj}")
            for subj in SUBJECTS[i : i + 3]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text="Barcha fanlar", callback_data="subj:ALL")])
    rows.append([InlineKeyboardButton(text="Orqaga", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def grades_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text=f"{g}-sinf", callback_data=f"grade:{g}")
            for g in GRADES[:3]
        ],
        [
            InlineKeyboardButton(text=f"{g}-sinf", callback_data=f"grade:{g}")
            for g in GRADES[3:]
        ],
        [InlineKeyboardButton(text="Barcha sinflar", callback_data="grade:0")],
        [InlineKeyboardButton(text="Orqaga", callback_data="menu:main")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def difficulty_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Oson", callback_data="diff:Oson"),
                InlineKeyboardButton(text="O'rta", callback_data="diff:O'rta"),
                InlineKeyboardButton(text="Qiyin", callback_data="diff:Qiyin"),
            ],
            [InlineKeyboardButton(text="Aralash daraja", callback_data="diff:ALL")],
            [InlineKeyboardButton(text="Orqaga", callback_data="menu:main")],
        ]
    )


def question_kb(q_type: str, options_str: str) -> InlineKeyboardMarkup:
    buttons = []
    if q_type == "mcq" and options_str:
        opts = [o.strip() for o in options_str.split("|") if o.strip()]
        row = []
        for idx, opt in enumerate(opts):
            letter = opt[:1].upper() if opt else chr(65 + idx)
            row.append(InlineKeyboardButton(text=letter, callback_data=f"ans:{letter}"))
            if len(row) == 2:
                buttons.append(row)
                row = []
        if row:
            buttons.append(row)
    elif q_type == "tf":
        buttons.append(
            [
                InlineKeyboardButton(text="To'g'ri (True)", callback_data="ans:True"),
                InlineKeyboardButton(text="Noto'g'ri (False)", callback_data="ans:False"),
            ]
        )

    buttons.append(
        [
            InlineKeyboardButton(text="Boshqa savol", callback_data="next_q"),
            InlineKeyboardButton(text="Fan/Sinf/Daraja", callback_data="menu:main"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def pick_question(user: sqlite3.Row) -> sqlite3.Row | None:
    conn = get_conn()
    cur = conn.cursor()

    conditions = []
    params = []

    if user["subject"] and user["subject"] != "ALL":
        conditions.append("subject = ?")
        params.append(user["subject"])

    if user["grade"] and int(user["grade"]) != 0:
        conditions.append("grade = ?")
        params.append(int(user["grade"]))

    if user["difficulty"] and user["difficulty"] != "ALL":
        conditions.append("difficulty = ?")
        params.append(user["difficulty"])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    cur.execute(f"SELECT * FROM questions {where_sql}", params)
    rows = cur.fetchall()

    if not rows:
        cur.execute("SELECT * FROM questions")
        rows = cur.fetchall()

    conn.close()
    if not rows:
        return None
    return random.choice(rows)


async def send_next_question(message: Message, user_id: int) -> None:
    user = ensure_user(user_id)
    q = pick_question(user)
    if not q:
        await message.answer("Bazadagi savollar topilmadi.", reply_markup=main_menu_kb())
        return

    update_user_state(user_id, current_question_id=q["id"])

    type_labels = {
        "mcq": "Variantli (A/B/C/D)",
        "tf": "To'g'ri / Noto'g'ri",
        "open": "Yozma javob",
    }
    type_text = type_labels.get(q["q_type"], q["q_type"])

    text = (
        f"Test boshlandi!\n"
        f"{q['subject']} | {q['grade']}-sinf | {q['difficulty']}\n"
        f"Turi: {type_text}\n\n"
        f"{q['question']}"
    )

    if q["q_type"] == "mcq" and q["options"]:
        opts_formatted = "\n".join(o.strip() for o in q["options"].split("|") if o.strip())
        text += f"\n\n{opts_formatted}"
    elif q["q_type"] == "open":
        text += "\n\nJavobingizni matn ko'rinishida yuboring."

    await message.answer(text, reply_markup=question_kb(q["q_type"], q["options"]))


async def handle_answer(message: Message | CallbackQuery, user_id: int, submitted: str) -> None:
    user = ensure_user(user_id)
    q_id = user["current_question_id"]
    if not q_id:
        return

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM questions WHERE id = ?", (q_id,))
    q = cur.fetchone()
    conn.close()

    if not q:
        return

    correct_ans = q["answer"].strip()
    is_correct = submitted.strip().lower() == correct_ans.lower()

    new_total = user["total_answered"] + 1
    new_score = user["score"] + (1 if is_correct else 0)
    new_streak = (user["streak"] + 1) if is_correct else 0

    update_user_state(
        user_id,
        score=new_score,
        total_answered=new_total,
        streak=new_streak,
        current_question_id=None,
    )

    if is_correct:
        feedback = f"To'g'ri javob! (Ball: {new_score}/{new_total}, Ketma-ket: {new_streak})"
    else:
        feedback = f"Noto'g'ri javob. To'g'ri javob: {correct_ans}"

    if isinstance(message, CallbackQuery):
        await message.message.answer(feedback)
        await send_next_question(message.message, user_id)
    else:
        await message.answer(feedback)
        await send_next_question(message, user_id)


async def on_start(message: Message) -> None:
    ensure_user(message.from_user.id)
    text = (
        "Testlar BOR botiga xush kelibsiz!\n"
        "Avval Fan yoki Sinfni tanlang, keyin Darajani belgilang.\n\n"
        "Buyruqlar: /test, /daily, /stats, /subjects"
    )
    await message.answer(text, reply_markup=main_menu_kb())


async def on_test(message: Message) -> None:
    await send_next_question(message, message.from_user.id)


async def on_daily(message: Message) -> None:
    update_user_state(message.from_user.id, subject="ALL", grade=0, difficulty="ALL")
    await send_next_question(message, message.from_user.id)


async def on_stats(message: Message) -> None:
    user = ensure_user(message.from_user.id)
    total = user["total_answered"]
    score = user["score"]
    pct = round((score / total) * 100, 1) if total > 0 else 0.0

    query_str = urlencode(
        {
            "subject": user["subject"] or "ALL",
            "grade": user["grade"] or 0,
            "difficulty": user["difficulty"] or "ALL",
            "score": score,
            "total": total,
        }
    )
    link = f"{SITE_URL}/?{query_str}"

    text = (
        f"Natijalaringiz:\n"
        f"To'g'ri javoblar: {score}/{total} ({pct}%)\n"
        f"Ketma-ket to'g'ri javoblar: {user['streak']}\n"
        f"Sayt havolasi: {link}"
    )
    await message.answer(text)


async def on_subjects(message: Message) -> None:
    await message.answer("Fanni tanlang:", reply_markup=subjects_kb())


async def on_callback(callback: CallbackQuery) -> None:
    data = callback.data or ""
    user_id = callback.from_user.id
    ensure_user(user_id)

    if data == "menu:main":
        await callback.message.edit_text("Test rejimini tanlang:", reply_markup=main_menu_kb())
    elif data == "menu:subject":
        await callback.message.edit_text("Fanni tanlang:", reply_markup=subjects_kb())
    elif data == "menu:grade":
        await callback.message.edit_text("Sinfni tanlang:", reply_markup=grades_kb())
    elif data == "quick_test":
        update_user_state(user_id, subject="ALL", grade=0, difficulty="ALL")
        await send_next_question(callback.message, user_id)
    elif data.startswith("subj:"):
        subj = data.split(":", 1)[1]
        update_user_state(user_id, subject=subj)
        label = "Barcha fanlar" if subj == "ALL" else subj
        await callback.message.edit_text(
            f"Fan tanlandi: {label}\nEndi Darajani tanlang:",
            reply_markup=difficulty_kb(),
        )
    elif data.startswith("grade:"):
        grade_val = int(data.split(":", 1)[1])
        update_user_state(user_id, grade=grade_val)
        label = "Barcha sinflar" if grade_val == 0 else f"{grade_val}-sinf"
        await callback.message.edit_text(
            f"Sinf tanlandi: {label}\nEndi Darajani tanlang:",
            reply_markup=difficulty_kb(),
        )
    elif data.startswith("diff:"):
        diff = data.split(":", 1)[1]
        update_user_state(user_id, difficulty=diff)
        await send_next_question(callback.message, user_id)
    elif data == "next_q":
        await send_next_question(callback.message, user_id)
    elif data.startswith("ans:"):
        ans = data.split(":", 1)[1]
        await handle_answer(callback, user_id, ans)

    await callback.answer()


async def on_text_message(message: Message) -> None:
    if not message.text or message.text.startswith("/"):
        return
    await handle_answer(message, message.from_user.id, message.text.strip())


async def main() -> None:
    if not BOT_TOKEN:
        print("BOT_TOKEN topilmadi!")
        return

    init_db()
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()

    dp.message.register(on_start, CommandStart())
    dp.message.register(on_test, Command("test"))
    dp.message.register(on_daily, Command("daily"))
    dp.message.register(on_stats, Command("stats"))
    dp.message.register(on_subjects, Command("subjects"))
    dp.callback_query.register(on_callback)
    dp.message.register(on_text_message, F.text)

    print("Bot ishga tushdi...")
    while True:
        try:
            await dp.start_polling(bot, polling_timeout=20)
        except Exception as e:
            print(f"Ulanish uzildi, 3 soniyada qayta ulanadi: {e}")
            await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(main())
