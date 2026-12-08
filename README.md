# -testlar-bor-bot
Uzbek Telegram Quiz Bot
import asyncio
import os
import aiosqlite
from aiogram import Bot, Dispatcher
from aiogram import BaseMiddleware, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import BaseFilter, Command, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    TelegramObject,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import html
import logging
import math
from pathlib import Path
import sys
import time
from typing import Any, Awaitable, Callable, TypedDict
from dotenv import load_dotenv

load_dotenv()


# ==============================================================================
# 1. CONFIGURATION
# ==============================================================================

@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: tuple[int, ...]
    db_path: Path
    default_language: str


def _parse_admin_ids(raw: str) -> tuple[int, ...]:
    ids: list[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned and cleaned.lstrip("-").isdigit():
            ids.append(int(cleaned))
    return tuple(dict.fromkeys(ids))


def load_config(*, require_token: bool = True) -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if require_token and not token:
        raise RuntimeError(
            "BOT_TOKEN is not set. Add BOT_TOKEN=<your_bot_token> to your .env file."
        )

    admin_ids = _parse_admin_ids(os.getenv("ADMIN_IDS", ""))
    db_path = Path(os.getenv("DB_PATH", "data/testlar_bor.db")).expanduser()
    default_language = os.getenv("DEFAULT_LANGUAGE", "uz").strip() or "uz"
    if default_language not in {"uz", "uz_cyrl", "en"}:
        default_language = "uz"

    return Config(
        bot_token=token,
        admin_ids=admin_ids,
        db_path=db_path,
        default_language=default_language,
    )


# ==============================================================================
# 2. CURRICULUM QUESTION BANK (GRADES 1–11) & ACHIEVEMENTS
# ==============================================================================

class QuestionSeed(TypedDict):
    subject: str
    grade: int
    difficulty: str
    question_text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str
    explanation: str


SUBJECTS: tuple[str, ...] = (
    "Matematika",
    "Ona tili",
    "Ingliz tili",
    "Tarix",
    "Geografiya",
    "Biologiya",
    "Fizika",
    "Kimyo",
    "Informatika",
)

ACHIEVEMENT_DEFS: tuple[dict[str, str], ...] = (
    {"key": "first_test", "icon": "🎯", "target": "1"},
    {"key": "five_tests", "icon": "📘", "target": "5"},
    {"key": "ten_tests", "icon": "🏅", "target": "10"},
    {"key": "twenty_five_tests", "icon": "👑", "target": "25"},
    {"key": "perfect_score", "icon": "💯", "target": "100"},
    {"key": "streak_3", "icon": "🔥", "target": "3"},
    {"key": "streak_7", "icon": "⚡", "target": "7"},
    {"key": "daily_hero", "icon": "📅", "target": "1"},
    {"key": "mistake_fixer", "icon": "🛠", "target": "3"},
    {"key": "points_500", "icon": "⭐", "target": "500"},
    {"key": "points_1500", "icon": "🎓", "target": "1500"},
    {"key": "multi_subject", "icon": "🌍", "target": "5"},
)

INITIAL_QUESTIONS: list[QuestionSeed] = [
    # 1-SINF
    {"subject": "Matematika", "grade": 1, "difficulty": "easy", "question_text": "7 + 5 nechiga teng?", "option_a": "11", "option_b": "12", "option_c": "13", "option_d": "10", "correct_option": "B", "explanation": "7 ga 5 ni qo‘shsak, 12 hosil bo‘ladi."},

{"subject": "Matematika", "grade": 1, "difficulty": "easy", "question_text": "15 - 6 nechiga teng?", "option_a": "8", "option_b": "10", "option_c": "9", "option_d": "7", "correct_option": "C", "explanation": "15 dan 6 ni ayirsak, 9 qoladi."},
    {"subject": "Matematika", "grade": 1, "difficulty": "medium", "question_text": "Savatda 9 ta olma bor edi. Yana 6 ta olma solindi. Savatda jami nechta olma bo‘ldi?", "option_a": "14 ta", "option_b": "15 ta", "option_c": "16 ta", "option_d": "13 ta", "correct_option": "B", "explanation": "9 + 6 = 15 ta olma."},
    {"subject": "Matematika", "grade": 1, "difficulty": "hard", "question_text": "20 dan kichik eng katta ikki xonali son qaysi?", "option_a": "18", "option_b": "20", "option_c": "19", "option_d": "10", "correct_option": "C", "explanation": "20 dan kichik eng katta butun son 19 dir."},
    {"subject": "Ona tili", "grade": 1, "difficulty": "easy", "question_text": "O‘zbek alifbosida nechta unli harf bor?", "option_a": "5 ta", "option_b": "6 ta", "option_c": "7 ta", "option_d": "8 ta", "correct_option": "B", "explanation": "O‘zbek tilida 6 ta unli tovush va harf bor: a, o, i, u, o‘, e."},
    {"subject": "Ona tili", "grade": 1, "difficulty": "medium", "question_text": "Qaysi so‘zda 2 ta bo‘g‘in bor?", "option_a": "Maktab", "option_b": "Kitobxon", "option_c": "Gul", "option_d": "O‘quvchilar", "correct_option": "A", "explanation": "Mak-tab so‘zi ikki bo‘g‘indan iborat."},
    {"subject": "Ingliz tili", "grade": 1, "difficulty": "easy", "question_text": "Ingliz tilida «olma» so‘zi qanday aytiladi?", "option_a": "Banana", "option_b": "Apple", "option_c": "Book", "option_d": "Cat", "correct_option": "B", "explanation": "Apple — olma degan ma’noni anglatadi."},
    {"subject": "Ingliz tili", "grade": 1, "difficulty": "medium", "question_text": "«Red» so‘zining tarjimasi qaysi?", "option_a": "Ko‘k", "option_b": "Yashil", "option_c": "Qizil", "option_d": "Sariq", "correct_option": "C", "explanation": "Red — qizil rang."},
    # 2-SINF
    {"subject": "Matematika", "grade": 2, "difficulty": "easy", "question_text": "4 × 6 nechiga teng?", "option_a": "20", "option_b": "24", "option_c": "28", "option_d": "18", "correct_option": "B", "explanation": "Ko‘paytirish jadvaliga ko‘ra 4 × 6 = 24."},
    {"subject": "Matematika", "grade": 2, "difficulty": "medium", "question_text": "45 + 37 yig‘indisini toping.", "option_a": "72", "option_b": "81", "option_c": "82", "option_d": "83", "correct_option": "C", "explanation": "45 + 37 = 82."},
    {"subject": "Matematika", "grade": 2, "difficulty": "hard", "question_text": "1 metr necha santimetrga teng?", "option_a": "10 sm", "option_b": "50 sm", "option_c": "100 sm", "option_d": "1000 sm", "correct_option": "C", "explanation": "1 metr = 100 santimetr."},
    {"subject": "Ona tili", "grade": 2, "difficulty": "easy", "question_text": "«Kim?» so‘rog‘iga javob bo‘ladigan so‘zni toping.", "option_a": "Stol", "option_b": "Shifokor", "option_c": "Chiroyli", "option_d": "Yugurdi", "correct_option": "B", "explanation": "Shaxs bildiruvchi so‘zlar «kim?» so‘rog‘iga javob beradi."},
    {"subject": "Ona tili", "grade": 2, "difficulty": "medium", "question_text": "Qaysi gap oxiriga so‘roq belgisi (?) qo‘yiladi?", "option_a": "Bugun havo juda iliq", "option_b": "Sen darsingni tayyorladingmi", "option_c": "Men maktabga bordim", "option_d": "Bahor fasli kirib keldi", "correct_option": "B", "explanation": "So‘roq mazmunidagi gap oxiriga so‘roq belgisi qo‘yiladi."},
    {"subject": "Ingliz tili", "grade": 2, "difficulty": "easy", "question_text": "«Seven» qaysi raqamni bildiradi?", "option_a": "6", "option_b": "7", "option_c": "8", "option_d": "9", "correct_option": "B", "explanation": "Seven — 7 raqami."},
    {"subject": "Ingliz tili", "grade": 2, "difficulty": "medium", "question_text": "Bo‘sh joyni to‘ldiring: I ___ a student.", "option_a": "is", "option_b": "are", "option_c": "am", "option_d": "be", "correct_option": "C", "explanation": "«I» olmoshi bilan «am» shakli ishlatiladi."},

{"subject": "Geografiya", "grade": 2, "difficulty": "easy", "question_text": "Quyosh qaysi tomondan chiqadi?", "option_a": "G‘arbdan", "option_b": "Shimoldan", "option_c": "Sharqdan", "option_d": "Janubdan", "correct_option": "C", "explanation": "Quyosh har doim sharq tomondan chiqadi."},
    # 3-SINF
    {"subject": "Matematika", "grade": 3, "difficulty": "easy", "question_text": "56 : 8 nechiga teng?", "option_a": "6", "option_b": "7", "option_c": "8", "option_d": "9", "correct_option": "B", "explanation": "7 × 8 = 56, demak 56 : 8 = 7."},
    {"subject": "Matematika", "grade": 3, "difficulty": "medium", "question_text": "Tomoni 5 sm bo‘lgan kvadratning perimetri necha sm?", "option_a": "10 sm", "option_b": "15 sm", "option_c": "20 sm", "option_d": "25 sm", "correct_option": "C", "explanation": "Kvadratning perimetri P = 4 × a = 4 × 5 = 20 sm."},
    {"subject": "Matematika", "grade": 3, "difficulty": "hard", "question_text": "2 soat 15 minut jami necha minutga teng?", "option_a": "120 minut", "option_b": "135 minut", "option_c": "145 minut", "option_d": "115 minut", "correct_option": "B", "explanation": "2 soat = 120 minut. 120 + 15 = 135 minut."},
    {"subject": "Ona tili", "grade": 3, "difficulty": "easy", "question_text": "«Tez» so‘zining ma’nodosh (sinonim) juftini toping.", "option_a": "Sekin", "option_b": "Chaqqon", "option_c": "Og‘ir", "option_d": "Uzun", "correct_option": "B", "explanation": "Tez va chaqqon so‘zlari yaqin ma’noli so‘zlardir."},
    {"subject": "Ona tili", "grade": 3, "difficulty": "medium", "question_text": "Qaysi so‘z xato yozilgan?", "option_a": "Kitob", "option_b": "Maktab", "option_c": "Qalam", "option_d": "Dafdar", "correct_option": "D", "explanation": "To‘g‘ri yozilishi — «daftar»."},
    {"subject": "Ingliz tili", "grade": 3, "difficulty": "easy", "question_text": "«Monday» haftaning qaysi kuni?", "option_a": "Yakshanba", "option_b": "Dushanba", "option_c": "Seshanba", "option_d": "Juma", "correct_option": "B", "explanation": "Monday — dushanba kuni."},
    {"subject": "Biologiya", "grade": 3, "difficulty": "easy", "question_text": "O‘simliklar oziqlanishi uchun qaysi gaz zarur?", "option_a": "Karbonat angidrid", "option_b": "Azot", "option_c": "Vodorod", "option_d": "Geliy", "correct_option": "A", "explanation": "O‘simliklar fotosintez jarayonida karbonat angidrid gazini yutadi."},
    {"subject": "Geografiya", "grade": 3, "difficulty": "medium", "question_text": "O‘zbekiston Respublikasining poytaxti qaysi shahar?", "option_a": "Samarqand", "option_b": "Buxoro", "option_c": "Toshkent", "option_d": "Xiva", "correct_option": "C", "explanation": "O‘zbekistonning poytaxti — Toshkent shahri."},
    # 4-SINF
    {"subject": "Matematika", "grade": 4, "difficulty": "easy", "question_text": "125 × 8 nechiga teng?", "option_a": "900", "option_b": "1000", "option_c": "1020", "option_d": "800", "correct_option": "B", "explanation": "125 × 8 = 1000."},
    {"subject": "Matematika", "grade": 4, "difficulty": "medium", "question_text": "Bo‘yi 9 sm, eni 4 sm bo‘lgan to‘g‘ri to‘rtburchakning yuzi qancha?", "option_a": "26 sm²", "option_b": "32 sm²", "option_c": "36 sm²", "option_d": "13 sm²", "correct_option": "C", "explanation": "To‘g‘ri to‘rtburchak yuzi S = a × b = 9 × 4 = 36 sm²."},
    {"subject": "Matematika", "grade": 4, "difficulty": "hard", "question_text": "Poyezd 60 km/soat tezlik bilan 4 soat yurdi. U necha kilometr yo‘l bosdi?", "option_a": "180 km", "option_b": "220 km", "option_c": "240 km", "option_d": "260 km", "correct_option": "C", "explanation": "Masofa S = v × t = 60 × 4 = 240 km."},
    {"subject": "Ona tili", "grade": 4, "difficulty": "medium", "question_text": "«Chiroyli gul ochildi» gapida sifat qaysi so‘z?", "option_a": "Gul", "option_b": "Ochildi", "option_c": "Chiroyli", "option_d": "Gapda sifat yo‘q", "correct_option": "C", "explanation": "«Chiroyli» — predmetning belgisini bildiruvchi sifat so‘z turkumi."},

{"subject": "Tarix", "grade": 4, "difficulty": "easy", "question_text": "O‘zbekiston Davlat mustaqilligi qachon e’lon qilingan?", "option_a": "1991-yil 1-sentabr", "option_b": "1992-yil 8-dekabr", "option_c": "1990-yil 20-iyun", "option_d": "1991-yil 18-noyabr", "correct_option": "A", "explanation": "O‘zbekiston mustaqilligi 1991-yil 31-avgustda e’lon qilinib, 1-sentabr Mustaqillik kuni deb belgilangan."},
    {"subject": "Geografiya", "grade": 4, "difficulty": "medium", "question_text": "Yer yuzasida nechta materik mavjud?", "option_a": "5 ta", "option_b": "6 ta", "option_c": "7 ta", "option_d": "4 ta", "correct_option": "B", "explanation": "Yer yuzasida 6 ta materik bor: Yevrosiyo, Afrika, Shimoliy Amerika, Janubiy Amerika, Avstraliya va Antarktida."},
    {"subject": "Ingliz tili", "grade": 4, "difficulty": "medium", "question_text": "«Book» so‘zining ko‘plik shakli qaysi?", "option_a": "Bookes", "option_b": "Books", "option_c": "Bookies", "option_d": "Book", "correct_option": "B", "explanation": "Ko‘plik yasash uchun -s qo‘shimchasi qo‘shiladi: books."},
    {"subject": "Biologiya", "grade": 4, "difficulty": "easy", "question_text": "Qaysi hayvon sutemizuvchilar sinfiga kiradi?", "option_a": "Burgut", "option_b": "Toshbaqa", "option_c": "Delfin", "option_d": "Ilon", "correct_option": "C", "explanation": "Delfin dengizda yashasa ham sutemizuvchi hayvondir."},
    # 5-SINF
    {"subject": "Matematika", "grade": 5, "difficulty": "easy", "question_text": "3/4 + 1/4 kasrlar yig‘indisi nechiga teng?", "option_a": "4/8", "option_b": "1", "option_c": "2/4", "option_d": "3/4", "correct_option": "B", "explanation": "Maxrajlari bir xil: (3 + 1) / 4 = 4/4 = 1."},
    {"subject": "Matematika", "grade": 5, "difficulty": "medium", "question_text": "3x + 7 = 22 tenglamada x nechiga teng?", "option_a": "3", "option_b": "4", "option_c": "5", "option_d": "6", "correct_option": "C", "explanation": "3x = 22 - 7 = 15, demak x = 15 / 3 = 5."},
    {"subject": "Matematika", "grade": 5, "difficulty": "hard", "question_text": "24 va 36 sonlarining eng katta umumiy bo‘luvchisi (EKUB) nechiga teng?", "option_a": "6", "option_b": "8", "option_c": "12", "option_d": "18", "correct_option": "C", "explanation": "24 va 36 ni bo‘luvchi eng katta umumiy son 12 dir."},
    {"subject": "Ona tili", "grade": 5, "difficulty": "medium", "question_text": "O‘zbek tilida nechta kelishik bor?", "option_a": "4 ta", "option_b": "5 ta", "option_c": "6 ta", "option_d": "7 ta", "correct_option": "C", "explanation": "Bosh, qaratqich, tushum, jo‘nalish, o‘rin-payt va chiqish kelishiklari — jami 6 ta."},
    {"subject": "Tarix", "grade": 5, "difficulty": "easy", "question_text": "«Avesto» qaysi dinning muqaddas kitobi hisoblanadi?", "option_a": "Buddaviylik", "option_b": "Zardushtiylik", "option_c": "Xristianlik", "option_d": "Moniylik", "correct_option": "B", "explanation": "Avesto zardushtiylik dinining muqaddas kitobidir."},
    {"subject": "Geografiya", "grade": 5, "difficulty": "easy", "question_text": "Dunyodagi eng katta okean qaysi?", "option_a": "Atlantika okeani", "option_b": "Hind okeani", "option_c": "Tinch okeani", "option_d": "Shimoliy Muz okeani", "correct_option": "C", "explanation": "Tinch okeani maydoni va chuqurligi bo‘yicha eng katta okeandir."},
    {"subject": "Biologiya", "grade": 5, "difficulty": "medium", "question_text": "Barcha tirik organizmlarning eng kichik tuzilish birligi nima?", "option_a": "To‘qima", "option_b": "Hujayra", "option_c": "Organ", "option_d": "Atom", "correct_option": "B", "explanation": "Hujayra barcha tirik organizmlarning asosiy tuzilish va funksional birligidir."},
    {"subject": "Informatika", "grade": 5, "difficulty": "easy", "question_text": "Kompyuterning «miyasi» deb ataladigan asosiy qurilma qaysi?", "option_a": "Monitor", "option_b": "Sichqoncha", "option_c": "Protsessor (CPU)", "option_d": "Printer", "correct_option": "C", "explanation": "Protsessor barcha hisob-kitob va buyruqlarni bajaradi."},

{"subject": "Ingliz tili", "grade": 5, "difficulty": "medium", "question_text": "Qaysi gap Present Simple zamonida to‘g‘ri tuzilgan?", "option_a": "She go to school every day.", "option_b": "She goes to school every day.", "option_c": "She going to school every day.", "option_d": "She is goes to school every day.", "correct_option": "B", "explanation": "3-shaxs birlikda (he/she/it) fe’lga -s/-es qo‘shiladi: goes."},
    {"subject": "Matematika", "grade": 5, "difficulty": "easy", "question_text": "1 kilogramm necha grammga teng?", "option_a": "100 g", "option_b": "500 g", "option_c": "1000 g", "option_d": "10000 g", "correct_option": "C", "explanation": "1 kg = 1000 g."},
    # 6-SINF
    {"subject": "Matematika", "grade": 6, "difficulty": "easy", "question_text": "-12 + 19 nechiga teng?", "option_a": "-7", "option_b": "7", "option_c": "31", "option_d": "-31", "correct_option": "B", "explanation": "19 - 12 = 7."},
    {"subject": "Matematika", "grade": 6, "difficulty": "medium", "question_text": "200 sonining 25 foizi nechiga teng?", "option_a": "25", "option_b": "40", "option_c": "50", "option_d": "75", "correct_option": "C", "explanation": "200 × 25 / 100 = 50."},
    {"subject": "Matematika", "grade": 6, "difficulty": "hard", "question_text": "Proporsiyadan x ni toping: 6 : x = 12 : 18", "option_a": "8", "option_b": "9", "option_c": "10", "option_d": "12", "correct_option": "B", "explanation": "12x = 6 × 18 = 108, demak x = 108 / 12 = 9."},
    {"subject": "Ona tili", "grade": 6, "difficulty": "medium", "question_text": "«Men», «sen», «u» so‘zlari qaysi olmosh turiga kiradi?", "option_a": "Ko‘rsatish olmoshi", "option_b": "Kishilik olmoshi", "option_c": "So‘roq olmoshi", "option_d": "Belgilash olmoshi", "correct_option": "B", "explanation": "Shaxslarni bildiruvchi olmoshlar kishilik olmoshlaridir."},
    {"subject": "Tarix", "grade": 6, "difficulty": "medium", "question_text": "Qadimgi Misrda podshohlar qanday unvon bilan atalgan?", "option_a": "Imperator", "option_b": "Fir’avn", "option_c": "Sulton", "option_d": "Shoh", "correct_option": "B", "explanation": "Qadimgi Misr hukmdorlari fir’avn deb atalgan."},
    {"subject": "Geografiya", "grade": 6, "difficulty": "medium", "question_text": "Yerning qaysi qobig‘i suv qobig‘i hisoblanadi?", "option_a": "Litosfera", "option_b": "Atmosfera", "option_c": "Gidrosfera", "option_d": "Biosfera", "correct_option": "C", "explanation": "Gidrosfera — Yerning barcha suv qatlamidir."},
    {"subject": "Biologiya", "grade": 6, "difficulty": "easy", "question_text": "O‘simliklarda fotosintez jarayoni asosan qaysi organda kechadi?", "option_a": "Ildizda", "option_b": "Poyada", "option_c": "Bargda", "option_d": "Urug‘da", "correct_option": "C", "explanation": "Barglardagi xloroplastlar fotosintez jarayonini amalga oshiradi."},
    {"subject": "Fizika", "grade": 6, "difficulty": "easy", "question_text": "Xalqaro birliklar tizimida (SI) massa birligi nima?", "option_a": "Gramm", "option_b": "Kilogramm", "option_c": "Tonna", "option_d": "Nyuton", "correct_option": "B", "explanation": "SI tizimida massaning asosiy birligi — kilogramm (kg)."},
    {"subject": "Informatika", "grade": 6, "difficulty": "medium", "question_text": "1 bayt necha bitga teng?", "option_a": "4 bit", "option_b": "8 bit", "option_c": "16 bit", "option_d": "1024 bit", "correct_option": "B", "explanation": "1 bayt = 8 bit."},
    {"subject": "Ingliz tili", "grade": 6, "difficulty": "medium", "question_text": "«Go» fe’lining Past Simple (o‘tgan zamon) shakli qaysi?", "option_a": "Goed", "option_b": "Gone", "option_c": "Went", "option_d": "Going", "correct_option": "C", "explanation": "Go noto‘g‘ri fe’l bo‘lib, Past Simple shakli «went» dir."},
    {"subject": "Matematika", "grade": 6, "difficulty": "easy", "question_text": "Eng kichik tub son qaysi?", "option_a": "0", "option_b": "1", "option_c": "2", "option_d": "3", "correct_option": "C", "explanation": "1 tub son emas. Eng kichik va yagona juft tub son — 2."},

{"subject": "Tarix", "grade": 6, "difficulty": "easy", "question_text": "Al-Xorazmiy qaysi fanning asoschilaridan biri hisoblanadi?", "option_a": "Algebra", "option_b": "Kimyo", "option_c": "Botanika", "option_d": "Geologiya", "correct_option": "A", "explanation": "Muhammad ibn Muso al-Xorazmiyning «Al-jabr» asari algebra faniga asos solgan."},
    # 7-SINF
    {"subject": "Matematika", "grade": 7, "difficulty": "easy", "question_text": "Uchburchakning ichki burchaklari yig‘indisi nechiga teng?", "option_a": "90°", "option_b": "180°", "option_c": "270°", "option_d": "360°", "correct_option": "B", "explanation": "Har qanday uchburchak ichki burchaklarining yig‘indisi 180° ga teng."},
    {"subject": "Matematika", "grade": 7, "difficulty": "medium", "question_text": "(a + b)² formulasining to‘g‘ri yoyilmasi qaysi?", "option_a": "a² + b²", "option_b": "a² - 2ab + b²", "option_c": "a² + 2ab + b²", "option_d": "a² + ab + b²", "correct_option": "C", "explanation": "Qisqa ko‘paytirish formulasi: (a + b)² = a² + 2ab + b²."},
    {"subject": "Matematika", "grade": 7, "difficulty": "hard", "question_text": "2x - 3y = 11 va x = 7 bo‘lsa, y nechiga teng?", "option_a": "1", "option_b": "2", "option_c": "3", "option_d": "-1", "correct_option": "A", "explanation": "2(7) - 3y = 11 => 14 - 3y = 11 => 3y = 3 => y = 1."},
    {"subject": "Fizika", "grade": 7, "difficulty": "easy", "question_text": "Kuch birligi nima?", "option_a": "Joul", "option_b": "Nyuton", "option_c": "Paskal", "option_d": "Vatt", "correct_option": "B", "explanation": "Kuch Xalqaro tizimda Nyuton (N) bilan o‘lchanadi."},
    {"subject": "Fizika", "grade": 7, "difficulty": "medium", "question_text": "Suvning zichligi taxminan nechiga teng?", "option_a": "500 kg/m³", "option_b": "1000 kg/m³", "option_c": "1500 kg/m³", "option_d": "100 kg/m³", "correct_option": "B", "explanation": "Toza suvning zichligi 1000 kg/m³ (yoki 1 g/sm³) ga teng."},
    {"subject": "Kimyo", "grade": 7, "difficulty": "easy", "question_text": "Suvning kimyoviy formulasi qaysi?", "option_a": "CO₂", "option_b": "H₂O", "option_c": "O₂", "option_d": "NaCl", "correct_option": "B", "explanation": "Suv molekulasi ikki vodorod va bir kislorod atomidan tashkil topgan: H₂O."},
    {"subject": "Kimyo", "grade": 7, "difficulty": "medium", "question_text": "Kislorod elementining kimyoviy belgisi nima?", "option_a": "C", "option_b": "H", "option_c": "O", "option_d": "N", "correct_option": "C", "explanation": "Kislorod (Oxygenium) — O belgisi bilan ifodalanadi."},
    {"subject": "Tarix", "grade": 7, "difficulty": "medium", "question_text": "Amir Temur qaysi yili tavallud topgan?", "option_a": "1336-yil", "option_b": "1370-yil", "option_c": "1405-yil", "option_d": "1340-yil", "correct_option": "A", "explanation": "Amir Temur 1336-yil 9-aprelda Kesh (Shahrisabz) yaqinida tug‘ilgan."},
    {"subject": "Geografiya", "grade": 7, "difficulty": "medium", "question_text": "Dunyodagi eng uzun daryo qaysi?", "option_a": "Amudaryo", "option_b": "Nil", "option_c": "Missisipi", "option_d": "Volga", "correct_option": "B", "explanation": "Afrikadagi Nil daryosi eng uzun daryolardandir."},
    {"subject": "Biologiya", "grade": 7, "difficulty": "medium", "question_text": "Hasharotlarning nechta oyog‘i bo‘ladi?", "option_a": "4 ta", "option_b": "6 ta", "option_c": "8 ta", "option_d": "10 ta", "correct_option": "B", "explanation": "Barcha hasharotlarda 3 juft, ya’ni 6 ta oyoq bo‘ladi."},
    {"subject": "Informatika", "grade": 7, "difficulty": "medium", "question_text": "Ikkilik sanoq sistemasida qaysi raqamlardan foydalaniladi?", "option_a": "1 va 2", "option_b": "0 va 1", "option_c": "0 dan 9 gacha", "option_d": "0, 1 va 2", "correct_option": "B", "explanation": "Ikkilik sanoq tizimi faqat 0 va 1 raqamlaridan iborat."},
    {"subject": "Ona tili", "grade": 7, "difficulty": "hard", "question_text": "Fe’lning qaysi mayli ish-harakatning bajarilishini buyruq yoki iltimos tarzida bildiradi?", "option_a": "Aniqlik mayli", "option_b": "Shart mayli", "option_c": "Buyruq-istak mayli", "option_d": "Maqsad mayli", "correct_option":

"C", "explanation": "Buyruq-istak mayli buyruq, da’vat, iltimos ma’nolarini bildiradi."},
    # 8-SINF
    {"subject": "Matematika", "grade": 8, "difficulty": "easy", "question_text": "√144 nechiga teng?", "option_a": "11", "option_b": "12", "option_c": "13", "option_d": "14", "correct_option": "B", "explanation": "12² = 144, shuning uchun √144 = 12."},
    {"subject": "Matematika", "grade": 8, "difficulty": "medium", "question_text": "x² - 5x + 6 = 0 kvadrat tenglamaning ildizlarini toping.", "option_a": "1 va 6", "option_b": "2 va 3", "option_c": "-2 va -3", "option_d": "-1 va 6", "correct_option": "B", "explanation": "Viyet teoremasiga ko‘ra: 2 + 3 = 5, 2 × 3 = 6. Ildizlari 2 va 3."},
    {"subject": "Matematika", "grade": 8, "difficulty": "hard", "question_text": "Katetlari 6 sm va 8 sm bo‘lgan to‘g‘ri burchakli uchburchakning gipotenuzasini toping.", "option_a": "9 sm", "option_b": "10 sm", "option_c": "12 sm", "option_d": "14 sm", "correct_option": "B", "explanation": "Pifagor teoremasi: c = √(6² + 8²) = √100 = 10 sm."},
    {"subject": "Fizika", "grade": 8, "difficulty": "medium", "question_text": "Zanjirning bir qismi uchun Om qonuni formulasi qaysi?", "option_a": "I = U / R", "option_b": "I = U × R", "option_c": "R = I / U", "option_d": "U = I / R", "correct_option": "A", "explanation": "Om qonuni: I = U / R."},
    {"subject": "Fizika", "grade": 8, "difficulty": "hard", "question_text": "Elektr tokining kuchi qaysi asbob bilan o‘lchanadi?", "option_a": "Voltmetr", "option_b": "Ampermetr", "option_c": "Ommetr", "option_d": "Barometr", "correct_option": "B", "explanation": "Tok kuchi ampermetr yordamida amper (A) da o‘lchanadi."},
    {"subject": "Fizika", "grade": 8, "difficulty": "easy", "question_text": "Normal atmosfera bosimida suv necha gradus Selsiyda qaynaydi?", "option_a": "0 °C", "option_b": "50 °C", "option_c": "100 °C", "option_d": "120 °C", "correct_option": "C", "explanation": "Normal bosimda toza suv 100 °C da qaynaydi."},
    {"subject": "Kimyo", "grade": 8, "difficulty": "medium", "question_text": "Osh tuzining kimyoviy formulasi qaysi?", "option_a": "KCl", "option_b": "NaCl", "option_c": "CaCO₃", "option_d": "HCl", "correct_option": "B", "explanation": "Osh tuzi natriy xlorid bo‘lib, formulasi NaCl."},
    {"subject": "Biologiya", "grade": 8, "difficulty": "easy", "question_text": "Inson yuragi nechta kameradan iborat?", "option_a": "2 ta", "option_b": "3 ta", "option_c": "4 ta", "option_d": "5 ta", "correct_option": "C", "explanation": "Inson yuragi 2 ta bo‘lmacha va 2 ta qorinchadan — jami 4 kameradan iborat."},
    {"subject": "Tarix", "grade": 8, "difficulty": "medium", "question_text": "Mirzo Ulug‘bek rasadxonasi qaysi shaharda qurilgan?", "option_a": "Buxoro", "option_b": "Samarqand", "option_c": "Toshkent", "option_d": "Hirot", "correct_option": "B", "explanation": "Mirzo Ulug‘bek Samarqandda mashhur rasadxona bunyod etgan."},
    {"subject": "Geografiya", "grade": 8, "difficulty": "medium", "question_text": "O‘zbekistondagi eng baland cho‘qqi qaysi?", "option_a": "Hazrati Sulton", "option_b": "Chimyon", "option_c": "Bobotog‘", "option_d": "Nurota", "correct_option": "A", "explanation": "Hazrati Sulton cho‘qqisi (4643 m) O‘zbekistonning eng baland nuqtalaridandir."},
    {"subject": "Ingliz tili", "grade": 8, "difficulty": "medium", "question_text": "To‘g‘ri variantni tanlang: She has lived here ___ 2018.", "option_a": "for", "option_b": "since", "option_c": "from", "option_d": "during", "correct_option": "B", "explanation": "Aniq boshlanish vaqti (2018) bilan «since» ishlatiladi."},
    {"subject": "Informatika", "grade": 8, "difficulty": "easy", "question_text": "1 Kilobayt (KB) kompyuter xotirasida necha baytga teng?", "option_a": "100 bayt", "option_b": "512 bayt", "option_c": "1024 bayt", "option_d": "2048 bayt", "correct_option": "C", "explanation": "1 KB = 1024 bayt."},

# 9-SINF
    {"subject": "Matematika", "grade": 9, "difficulty": "medium", "question_text": "Arifmetik progressiyada a₁ = 3, d = 4 bo‘lsa, a₅ nechiga teng?", "option_a": "15", "option_b": "19", "option_c": "23", "option_d": "17", "correct_option": "B", "explanation": "aₙ = a₁ + (n - 1)d => a₅ = 3 + 4 × 4 = 19."},
    {"subject": "Matematika", "grade": 9, "difficulty": "hard", "question_text": "sin(30°) + cos(60°) qiymatini hisoblang.", "option_a": "0", "option_b": "0.5", "option_c": "1", "option_d": "√3", "correct_option": "C", "explanation": "sin(30°) = 0.5 va cos(60°) = 0.5, yig‘indisi 1 ga teng."},
    {"subject": "Fizika", "grade": 9, "difficulty": "medium", "question_text": "Erkin tushish tezlanishi (g) Yer yuzasida taxminan nechiga teng?", "option_a": "9.8 m/s²", "option_b": "6.7 m/s²", "option_c": "12.5 m/s²", "option_d": "3.8 m/s²", "correct_option": "A", "explanation": "Yer yuzasida erkin tushish tezlanishi g ≈ 9.8 m/s²."},
    {"subject": "Kimyo", "grade": 9, "difficulty": "medium", "question_text": "Sulfat kislotaning kimyoviy formulasi qaysi?", "option_a": "HNO₃", "option_b": "H₂SO₄", "option_c": "H₃PO₄", "option_d": "H₂CO₃", "correct_option": "B", "explanation": "Sulfat kislota formulasi H₂SO₄ dir."},
    {"subject": "Kimyo", "grade": 9, "difficulty": "easy", "question_text": "Havoning asosiy qismini qaysi gaz tashkil qiladi (~78%)?", "option_a": "Kislorod", "option_b": "Azot", "option_c": "Karbonat angidrid", "option_d": "Argon", "correct_option": "B", "explanation": "Atmosfera havosining taxminan 78% ini azot (N₂) tashkil etadi."},
    {"subject": "Biologiya", "grade": 9, "difficulty": "medium", "question_text": "Irsiy axborotni saqlovchi asosiy molekula qaysi?", "option_a": "Oqsil", "option_b": "DNK", "option_c": "Glyukoza", "option_d": "Lipid", "correct_option": "B", "explanation": "DNK irsiy axborotni saqlaydi va naslga uzatadi."},
    {"subject": "Informatika", "grade": 9, "difficulty": "easy", "question_text": "Python dasturlash tilida ekranga matn chiqarish funksiyasi qaysi?", "option_a": "echo()", "option_b": "console.log()", "option_c": "print()", "option_d": "write()", "correct_option": "C", "explanation": "Pythonda ma’lumot chiqarish uchun print() funksiyasidan foydalaniladi."},
    {"subject": "Informatika", "grade": 9, "difficulty": "medium", "question_text": "HTML nimaning qisqartmasi?", "option_a": "HyperText Markup Language", "option_b": "High Text Machine Language", "option_c": "Hyperlink Text Model Language", "option_d": "Home Tool Markup Language", "correct_option": "A", "explanation": "HTML — HyperText Markup Language."},
    {"subject": "Ona tili", "grade": 9, "difficulty": "medium", "question_text": "Qo‘shma gap turlari to‘g‘ri berilgan qatorni toping.", "option_a": "Bog‘langan, ergashgan, bog‘lovchisiz", "option_b": "Sodda, yig‘iq, yoyiq", "option_c": "Undalmali, kirish so‘zli, ajratilgan", "option_d": "Atov, shaxssiz, to‘liqsiz", "correct_option": "A", "explanation": "Qo‘shma gaplar bog‘langan, ergashgan va bog‘lovchisiz turlarga bo‘linadi."},
    {"subject": "Tarix", "grade": 9, "difficulty": "medium", "question_text": "O‘zbekiston Respublikasi Konstitutsiyasi qachon qabul qilingan?", "option_a": "1991-yil 1-sentabr", "option_b": "1992-yil 8-dekabr", "option_c": "1993-yil 2-mart", "option_d": "1992-yil 2-iyul", "correct_option": "B", "explanation": "Konstitutsiya 1992-yil 8-dekabrda qabul qilingan."},
    {"subject": "Geografiya", "grade": 9, "difficulty": "easy", "question_text": "O‘zbekistonning g‘arbiy qismida joylashgan avtonom respublika qaysi?", "option_a": "Qoraqalpog‘iston Respublikasi", "option_b": "Xorazm viloyati", "option_c": "Navoiy viloyati", "option_d": "Buxoro viloyati", "correct_option": "A", "explanation": "Qoraqalpog‘iston Respublikasi O‘zbekiston tarkibidagi suveren respublikadir."},

{"subject": "Ingliz tili", "grade": 9, "difficulty": "hard", "question_text": "Shart gapni (Second Conditional) to‘ldiring: If I ___ rich, I would travel the world.", "option_a": "am", "option_b": "was/were", "option_c": "will be", "option_d": "have been", "correct_option": "B", "explanation": "Second Conditional: If + Past Simple, ... would + V1 (were/was)."},
    # 10-SINF
    {"subject": "Matematika", "grade": 10, "difficulty": "medium", "question_text": "log₂(32) qiymati nechiga teng?", "option_a": "4", "option_b": "5", "option_c": "6", "option_d": "16", "correct_option": "B", "explanation": "2⁵ = 32 bo‘lgani uchun log₂(32) = 5."},
    {"subject": "Matematika", "grade": 10, "difficulty": "hard", "question_text": "f(x) = x³ + 2x funksiyaning hosilasi f'(x) ni toping.", "option_a": "3x² + 2", "option_b": "x² + 2", "option_c": "3x + 2", "option_d": "3x² + 2x", "correct_option": "A", "explanation": "(x³ + 2x)' = 3x² + 2."},
    {"subject": "Fizika", "grade": 10, "difficulty": "medium", "question_text": "Ideal gaz holat tenglamasi (Mendeleyev-Klapeyron) qaysi?", "option_a": "PV = νRT", "option_b": "P = F / S", "option_c": "E = mc²", "option_d": "Q = cmΔT", "correct_option": "A", "explanation": "Mendeleyev-Klapeyron tenglamasi: PV = νRT."},
    {"subject": "Kimyo", "grade": 10, "difficulty": "medium", "question_text": "Metan gazining kimyoviy formulasi qaysi?", "option_a": "C₂H₆", "option_b": "CH₄", "option_c": "C₂H₄", "option_d": "C₃H₈", "correct_option": "B", "explanation": "Alkanlarning eng birinchi vakili metan — CH₄."},
    {"subject": "Biologiya", "grade": 10, "difficulty": "hard", "question_text": "Mitoz bo‘linish natijasida bitta ona hujayradan nechta qiz hujayra hosil bo‘ladi?", "option_a": "2 ta diploid", "option_b": "4 ta gaploid", "option_c": "2 ta gaploid", "option_d": "4 ta diploid", "correct_option": "A", "explanation": "Mitozda 2 ta diploid qiz hujayra hosil bo‘ladi."},
    {"subject": "Biologiya", "grade": 10, "difficulty": "easy", "question_text": "Inson organizmida D vitamini qaysi omil ta’sirida terida sintezlanadi?", "option_a": "Sovuq havo", "option_b": "Quyosh nuri (ultrabinafsha)", "option_c": "Toza suv", "option_d": "Tuz", "correct_option": "B", "explanation": "Quyoshning ultrabinafsha nurlari ta’sirida terida D vitamini hosil bo‘ladi."},
    {"subject": "Tarix", "grade": 10, "difficulty": "medium", "question_text": "O‘zbekiston Birlashgan Millatlar Tashkilotiga (BMT) qachon a’zo bo‘lgan?", "option_a": "1991-yil 29-dekabr", "option_b": "1992-yil 2-mart", "option_c": "1993-yil 15-may", "option_d": "1995-yil 1-yanvar", "correct_option": "B", "explanation": "1992-yil 2-martda O‘zbekiston BMT a’zosiga aylandi."},
    {"subject": "Geografiya", "grade": 10, "difficulty": "medium", "question_text": "Hindiston qaysi qit’ada joylashgan?", "option_a": "Yevropa", "option_b": "Afrika", "option_c": "Osiyo", "option_d": "Avstraliya", "correct_option": "C", "explanation": "Hindiston Janubiy Osiyoda joylashgan."},
    {"subject": "Informatika", "grade": 10, "difficulty": "hard", "question_text": "SQL tilida ma’lumotlar bazasidan yozuvlarni tanlab olish operatori qaysi?", "option_a": "INSERT", "option_b": "SELECT", "option_c": "UPDATE", "option_d": "DELETE", "correct_option": "B", "explanation": "SELECT operatori jadvaldan ma’lumotlarni o‘qish uchun ishlatiladi."},
    {"subject": "Ona tili", "grade": 10, "difficulty": "medium", "question_text": "Alisher Navoiyning «Xamsa» asari nechta dostondan iborat?", "option_a": "3 ta", "option_b": "4 ta", "option_c": "5 ta", "option_d": "7 ta", "correct_option": "C", "explanation": "«Xamsa» 5 dostondan iborat."},
    {"subject": "Ingliz tili", "grade": 10, "difficulty": "hard", "question_text": "Majhul nisbat (Passive Voice) gapini toping:", "option_a": "They built this bridge in 2020.", "option_b": "This bridge was built in 2020.", "option_c": "They are building a bridge.", "option_d": "Someone builds bridges.", "correct_option": "B", "explanation": "«was built» (to be + V3) majhul nisbat shaklini bildiradi."},

# 11-SINF
    {"subject": "Matematika", "grade": 11, "difficulty": "medium", "question_text": "∫ 2x dx aniqmas integrali nimaga teng?", "option_a": "x² + C", "option_b": "2x² + C", "option_c": "x + C", "option_d": "x³/3 + C", "correct_option": "A", "explanation": "∫ 2x dx = x² + C."},
    {"subject": "Matematika", "grade": 11, "difficulty": "hard", "question_text": "5 ta turli kitobni javonga necha xil usulda ketma-ket terish mumkin (5!)?", "option_a": "25", "option_b": "60", "option_c": "120", "option_d": "720", "correct_option": "C", "explanation": "5! = 5 × 4 × 3 × 2 × 1 = 120."},
    {"subject": "Fizika", "grade": 11, "difficulty": "medium", "question_text": "Yorug‘likning vakuumdagi tezligi taxminan nechiga teng?", "option_a": "3 × 10⁵ m/s", "option_b": "3 × 10⁸ m/s", "option_c": "3 × 10⁶ m/s", "option_d": "340 m/s", "correct_option": "B", "explanation": "Vakuumda yorug‘lik tezligi c ≈ 3 × 10⁸ m/s."},
    {"subject": "Fizika", "grade": 11, "difficulty": "hard", "question_text": "Foton energiyasi formulasi (Plank formulasi) qaysi?", "option_a": "E = hν", "option_b": "E = mv²/2", "option_c": "E = mgh", "option_d": "E = qU", "correct_option": "A", "explanation": "Plank formulasiga ko‘ra foton energiyasi E = hν."},
    {"subject": "Kimyo", "grade": 11, "difficulty": "hard", "question_text": "D.I. Mendeleyev davriy jadvalida uglerodning tartib raqami necha?", "option_a": "4", "option_b": "6", "option_c": "8", "option_d": "12", "correct_option": "B", "explanation": "Uglerod (C) 6-tartib raqamida joylashgan."},
    {"subject": "Biologiya", "grade": 11, "difficulty": "hard", "question_text": "Tirik organizmlar evolyutsiyasining tabiiy tanlanish nazariyasini kim yaratgan?", "option_a": "Gregor Mendel", "option_b": "Charlz Darvin", "option_c": "Lui Paster", "option_d": "Karl Linney", "correct_option": "B", "explanation": "Charlz Darvin tabiiy tanlanish nazariyasini yaratgan."},
    {"subject": "Tarix", "grade": 11, "difficulty": "hard", "question_text": "1991-yil 18-noyabrda O‘zbekistonning qaysi davlat ramzi tasdiqlangan?", "option_a": "Davlat madhiyasi", "option_b": "Davlat gerbi", "option_c": "Davlat bayrog‘i", "option_d": "Milliy valyuta", "correct_option": "C", "explanation": "1991-yil 18-noyabrda Davlat bayrog‘i qabul qilingan."},
    {"subject": "Geografiya", "grade": 11, "difficulty": "hard", "question_text": "O‘zbekiston hududining nechta davlat bilan umumiy quruqlik chegarasi bor?", "option_a": "4 ta", "option_b": "5 ta", "option_c": "6 ta", "option_d": "7 ta", "correct_option": "B", "explanation": "Qozog‘iston, Qirg‘iziston, Tojikiston, Turkmaniston va Afg‘oniston — 5 davlat."},
    {"subject": "Informatika", "grade": 11, "difficulty": "medium", "question_text": "HTTPS protokoli HTTP dan nimasi bilan farq qiladi?", "option_a": "Faqat tezligi bilan", "option_b": "Ma’lumotlarni shifrlashi (TLS/SSL) bilan", "option_c": "Rasm yuklamasligi bilan", "option_d": "Faqat mobil qurilmalarda ishlashi bilan", "correct_option": "B", "explanation": "HTTPS TLS/SSL orqali ma’lumotlarni shifrlab uzatadi."},
    {"subject": "Ona tili", "grade": 11, "difficulty": "hard", "question_text": "«O‘tkan kunlar» romanining muallifi kim?", "option_a": "Cho‘lpon", "option_b": "Abdulla Qodiriy", "option_c": "Oybek", "option_d": "G‘afur G‘ulom", "correct_option": "B", "explanation": "«O‘tkan kunlar» — Abdulla Qodiriyning mashhur romani."},
    {"subject": "Ingliz tili", "grade": 11, "difficulty": "hard", "question_text": "«Procrastinate» fe’lining ma’nosi nima?", "option_a": "Darhol bajarish", "option_b": "Ishni keyinga surish", "option_c": "Tezlashtirish", "option_d": "Bekor qilish", "correct_option": "B", "explanation": "Procrastinate — muhim ishni keyinga qoldirish."},
]


# ==============================================================================
# 3. LOCALIZATION (UZBEK LATIN, UZBEK CYRILLIC, ENGLISH) & FORMATTERS
# ==============================================================================

TRANSLATIONS: dict[str, dict[str, str]] = {
    "uz": {
        "lang_name": "🇺🇿 O‘zbekcha (Lotin)",
        "welcome": (
            "👋 <b>Assalomu alaykum, {name}!</b>\n\n"
            "<b>Testlar BOR</b> — 1-sinfdan 11-sinfgacha maktab fanlari bo‘yicha "
            "interaktiv test botiga xush kelibsiz!\n\n"
            "📌 Joriy sozlamangiz: <b>{grade}-sinf</b> | Daraja: <b>{difficulty}</b>\n"
            "Quyidagi menyudan bo‘lim tanlang yoki /test buyrug‘ini bosing."
        ),
        "menu_title": "🏠 <b>Asosiy menyu</b>\nKerakli bo‘limni tanlang:",
        "btn_start_test": "📝 Test boshlash",
        "btn_random": "🎲 Tasodifiy test",
        "btn_daily": "📅 Kunlik test",
        "btn_subjects": "📚 Fanlar",
        "btn_classes": "🏫 Sinflar (1–11)",
        "btn_mistakes": "❌ Xatolar",
        "btn_stats": "📊 Statistika",
        "btn_leaderboard": "🏆 Reyting",
        "btn_profile": "👤 Profil",
        "btn_settings": "⚙️ Sozlamalar",
        "btn_help": "❓ Yordam",
        "btn_cancel": "🚫 Bekor qilish",
        "btn_back_menu": "🏠 Asosiy menyu",
        "diff_easy": "🟢 Oson",
        "diff_medium": "🟡 O‘rta",
        "diff_hard": "🔴 Qiyin",
        "diff_mixed": "🔀 Aralash",
        "choose_subject": "📚 <b>Fanni tanlang:</b>",
        "choose_grade": "🏫 <b>Sinfni tanlang (1–11):</b>",
        "choose_difficulty": "🎯 <b>Qiyinlik darajasini tanlang:</b>",
        "choose_q_count": "🔢 <b>Nechta savol yechmoqchisiz?</b>",
        "all_subjects": "🌐 Barcha fanlar",
        "all_grades": "🏫 Barcha sinflar",
        "grade_overview": (
            "🏫 <b>{grade}-sinf</b>\n"
            "Ushbu sinf bo‘yicha bazada <b>{count}</b> ta faol savol mavjud.\n"
            "Fan tanlang yoki barcha fanlardan aralash test boshlang:"
        ),
        "difficulty_saved": "✅ Standart qiyinlik darajasi <b>{difficulty}</b> etib saqlandi.",
        "quiz_started": "🚀 <b>Test boshlandi!</b>\n📌 Rejim: {mode}\nSavollar soni: <b>{total}</b> ta.",
        "quiz_fallback_note": "ℹ️ Tanlangan filtrda savollar kam bo‘lgani uchun yaqin sinf/darajadan qo‘shimcha savollar qo‘shildi.",
        "no_questions": "😔 Hozircha bu bo‘limda savollar topilmadi. Boshqa fan yoki sinfni tanlab ko‘ring.",
        "answer_correct": "✅ <b>To‘g‘ri!</b> (+{pts} ball)",
        "answer_wrong": "❌ <b>Noto‘g‘ri!</b> To‘g‘ri javob: <b>{correct}</b>",
        "explanation_prefix": "💡 <i>Izoh:</i> {explanation}",
        "quiz_finished": (
            "🏁 <b>Test yakunlandi!</b>\n\n"
            "📌 Rejim: <b>{mode}</b>\n"
            "✅ To‘g‘ri javoblar: <b>{correct} / {total}</b> ({pct}%)\n"
            "⭐ To‘plangan ball: <b>+{earned} XP</b>{bonus_text}\n"
            "⏱ Sarflangan vaqt: <b>{duration}</b>\n"
            "🔥 Kunlik seriya: <b>{streak} kun</b>"
        ),
        "bonus_line": " (shu jumladan +{bonus} bonus!)",
        "unlocked_achievements": "\n\n🎉 <b>Yangi yutuqlar ochildi:</b>\n{items}",
        "daily_already_done": (
            "📅 <b>Bugungi kunlik test allaqachon bajarilgan!</b>\n\n"
            "✅ Natijangiz: <b>{score} / {total}</b>\n"
            "⭐ Olingan ball: <b>+{points} XP</b>\n"
            "Ertaga yangi savollar bilan qayting!"
        ),
        "daily_intro": (
            "📅 <b>Kunlik test ({today})</b>\n"
            "Bugun barcha foydalanuvchilar uchun bir xil <b>{total}</b> ta saralangan savol beriladi.\n"
            "Yakunlaganingizda <b>+25 XP</b> qo‘shimcha bonus olasiz!"
        ),
        "no_mistakes": "🎉 Ajoyib! Sizda hozircha tuzatilmagan xatolar yo‘q.",
        "mistakes_header": "❌ <b>Xatolar ustida ishlash</b> (Jami: {total} ta)\nQuyidagi savollarda xato qilgansiz:",
        "retry_from_mistakes": "🛠 Xatolardan {count} ta savol bilan mashq boshlandi! To‘g‘ri javob bersangiz, xatolar ro‘yxatidan o‘chiriladi.",

"retry_from_last": "🔁 Faol xatolar yo‘q, shu sababli oxirgi testingiz savollari qayta yuklandi!",
        "no_history": "📭 Siz hali birorta ham test yakunlamagansiz. /test buyrug‘i orqali boshlang!",
        "results_header": "📋 <b>So‘nggi natijalar</b>\n\n",
        "history_header": "🗂 <b>Testlar tarixi</b> ({page}/{pages}-sahifa)\n\n",
        "stats_card": (
            "📊 <b>Shaxsiy statistika</b>\n\n"
            "📝 Yechilgan testlar: <b>{tests}</b>\n"
            "❓ Jami savollar: <b>{questions}</b>\n"
            "✅ To‘g‘ri javoblar: <b>{correct}</b> ({accuracy}%)\n"
            "🏆 Eng yaxshi natija: <b>{best_pct}%</b>\n"
            "⭐ Umumiy ball: <b>{points} XP</b>\n"
            "🔥 Joriy seriya: <b>{streak} kun</b> (Rekord: {best_streak} kun)\n"
            "❌ Tuzatilmagan xatolar: <b>{mistakes}</b> ta"
        ),
        "profile_card": (
            "👤 <b>Foydalanuvchi profili</b>\n\n"
            "🆔 ID: <code>{user_id}</code>\n"
            "📛 Ism: <b>{name}</b>\n"
            "🎖 Daraja: <b>{level}</b>\n"
            "🏫 Sinf: <b>{grade}-sinf</b>\n"
            "🎯 Qiyinlik: <b>{difficulty}</b>\n"
            "🌐 Til: <b>{lang}</b>\n"
            "⭐ Umumiy ball: <b>{points} XP</b>\n"
            "🏅 Yutuqlar: <b>{ach_count}/{ach_total}</b>\n"
            "📅 Ro‘yxatdan o‘tgan: <b>{joined}</b>"
        ),
        "leaderboard_header": "🏆 <b>Reyting jadvali</b>{scope}\n\n",
        "leaderboard_empty": "Hozircha reytingda qatnashuvchilar yo‘q. Birinchi bo‘lib test yeching!",
        "leaderboard_your_rank": "\n📍 Sizning o‘rningiz: <b>#{rank}</b> / {total} ({points} XP)",
        "leaderboard_unranked": "\n📍 Reytingga kirish uchun kamida 1 ta test yakunlang.",
        "achievements_header": "🏅 <b>Yutuqlar ({unlocked}/{total})</b>\n\n",
        "progress_header": "📈 <b>O‘zlashtirish jarayoni</b>\n\n",
        "settings_card": (
            "⚙️ <b>Bot sozlamalari</b>\n\n"
            "🏫 Sinf: <b>{grade}-sinf</b>\n"
            "🎯 Standart qiyinlik: <b>{difficulty}</b>\n"
            "🔢 Testdagi savollar soni: <b>{q_count} ta</b>\n"
            "💡 Javobdan keyin izoh: <b>{expl}</b>\n"
            "🔔 Kunlik eslatma: <b>{rem}</b>\n"
            "🌐 Til: <b>{lang}</b>"
        ),
        "on": "Yoqilgan ✅",
        "off": "O‘chirilgan ❌",
        "choose_language": "🌐 <b>Interfeys tilini tanlang:</b>",
        "language_updated": "✅ Til muvaffaqiyatli o‘zgartirildi: <b>{lang}</b>",
        "feedback_prompt": (
            "💬 <b>Fikr va takliflar</b>\n\n"
            "Bot haqida taklifingiz, xatolik yoki savolingizni yozib yuboring.\n"
            "Bekor qilish uchun /cancel ni bosing."
        ),
        "feedback_saved": "✅ Rahmat! Xabaringiz (#{fid}) qabul qilindi va administratorlarga yuborildi.",
        "cancelled": "🚫 Joriy amal bekor qilindi. Asosiy menyuga qaytdingiz.",
        "nothing_to_cancel": "ℹ️ Hozir bekor qilinadigan faol jarayon yo‘q.",
        "help_text": (
            "❓ <b>Testlar BOR — Buyruqlar qo‘llanmasi</b>\n\n"
            "<b>Test yechish:</b>\n"
            "• /test — Fan, sinf va daraja tanlab test boshlash\n"
            "• /random — Tezkor tasodifiy test\n"
            "• /subjects — Fanlar bo‘yicha testlar\n"
            "• /classes — 1-sinfdan 11-sinfgacha sinflar\n"
            "• /difficulty — Qiyinlik darajasini tanlash\n"
            "• /daily — Kunlik test (+25 XP bonus)\n\n"
            "<b>Natija va tahlil:</b>\n"
            "• /results — So‘nggi test natijalari\n"
            "• /history — Barcha testlar tarixi\n"
            "• /mistakes — Xato qilingan savollar\n"
            "• /retry — Xatolar ustida qayta ishlash\n"
            "• /stats — Batafsil statistika\n"
            "• /profile — Shaxsiy profil\n"
            "• /leaderboard — Eng yaxshilar reytingi\n"

"• /achievements — Yutuqlar va nishonlar\n"
            "• /progress — Sinf va fanlar kesimida o‘sish\n\n"
            "<b>Boshqa buyruqlar:</b>\n"
            "• /settings — Sozlamalar\n"
            "• /language — Tilni o‘zgartirish\n"
            "• /feedback — Taklif va murojaat yuborish\n"
            "• /about — Bot haqida\n"
            "• /cancel — Faol test yoki jarayonni bekor qilish"
        ),
        "about_text": (
            "ℹ️ <b>Testlar BOR haqida</b>\n\n"
            "<b>Testlar BOR</b> — o‘quvchilar va abituriyentlar uchun 1–11-sinf maktab "
            "fanlari bo‘yicha bilimni sinash va mustahkamlashga mo‘ljallangan Telegram test boti.\n\n"
            "📚 Bazadagi faol savollar: <b>{q_count}</b> ta\n"
            "🧪 Fanlar soni: <b>{s_count}</b> ta\n"
            "🏫 Qamrov: <b>1–11-sinflar</b>\n"
            "⚙️ Texnologiya: Python + aiogram 3 + SQLite"
        ),
        "admin_denied": "⛔ Bu bo‘lim faqat administratorlar uchun.",
        "mode_test": "Maxsus test",
        "mode_random": "Tasodifiy test",
        "mode_subject": "Fan testi",
        "mode_class": "Sinf testi",
        "mode_daily": "Kunlik test",
        "mode_retry": "Xatolar ustida ishlash",
    },
    "uz_cyrl": {
        "lang_name": "🇺🇿 Ўзбекча (Кирилл)",
        "welcome": (
            "👋 <b>Ассалому алайкум, {name}!</b>\n\n"
            "<b>Testlar BOR</b> — 1-синфдан 11-синфгача мактаб фанлари бўйича "
            "интерактив тест ботига хуш келибсиз!\n\n"
            "📌 Жорий созламангиз: <b>{grade}-синф</b> | Даража: <b>{difficulty}</b>\n"
            "Қуйидаги менюдан бўлим танланг ёки /test буйруғини босинг."
        ),
        "menu_title": "🏠 <b>Асосий меню</b>\nКеракли бўлимни танланг:",
        "btn_start_test": "📝 Тест бошлаш",
        "btn_random": "🎲 Тасодифий тест",
        "btn_daily": "📅 Кунлик тест",
        "btn_subjects": "📚 Фанлар",
        "btn_classes": "🏫 Синфлар (1–11)",
        "btn_mistakes": "❌ Хатолар",
        "btn_stats": "📊 Статистика",
        "btn_leaderboard": "🏆 Рейтинг",
        "btn_profile": "👤 Профил",
        "btn_settings": "⚙️ Созламалар",
        "btn_help": "❓ Ёрдам",
        "btn_cancel": "🚫 Бекор қилиш",
        "btn_back_menu": "🏠 Асосий меню",
        "diff_easy": "🟢 Осон",
        "diff_medium": "🟡 Ўрта",
        "diff_hard": "🔴 Қийин",
        "diff_mixed": "🔀 Аралаш",
        "choose_subject": "📚 <b>Фанни танланг:</b>",
        "choose_grade": "🏫 <b>Синфни танланг (1–11):</b>",
        "choose_difficulty": "🎯 <b>Қийинлик даражасини танланг:</b>",
        "choose_q_count": "🔢 <b>Нечта савол ечмоқчисиз?</b>",
        "all_subjects": "🌐 Барча фанлар",
        "all_grades": "🏫 Барча синфлар",
        "quiz_started": "🚀 <b>Тест бошланди!</b>\n📌 Режим: {mode}\nСаволлар сони: <b>{total}</b> та.",
        "no_questions": "😔 Ҳозирча бу бўлимда саволлар топилмади.",
        "answer_correct": "✅ <b>Тўғри!</b> (+{pts} балл)",
        "answer_wrong": "❌ <b>Нотўғри!</b> Тўғри жавоб: <b>{correct}</b>",
        "explanation_prefix": "💡 <i>Изоҳ:</i> {explanation}",
        "quiz_finished": (
            "🏁 <b>Тест якунланди!</b>\n\n"
            "📌 Режим: <b>{mode}</b>\n"
            "✅ Тўғри жавоблар: <b>{correct} / {total}</b> ({pct}%)\n"
            "⭐ Тўпланган балл: <b>+{earned} XP</b>{bonus_text}\n"
            "⏱ Сарфланган вақт: <b>{duration}</b>\n"
            "🔥 Кунлик серия: <b>{streak} кун</b>"
        ),
        "no_mistakes": "🎉 Ажойиб! Сизда ҳозирча тузатилмаган хатолар йўқ.",
        "no_history": "📭 Сиз ҳали бирорта ҳам тест якунламагансиз. /test буйруғи орқали бошланг!",
        "cancelled": "🚫 Жорий амал бекор қилинди. Асосий менюга қайтдингиз.",
        "nothing_to_cancel": "ℹ️ Ҳозир бекор қилинадиган фаол жараён йўқ.",
        "choose_language": "🌐 <b>Интерфейс тилини танланг:</b>",

"language_updated": "✅ Тил муваффақиятли ўзгартирилди: <b>{lang}</b>",
        "admin_denied": "⛔ Бу бўлим фақат администраторлар учун.",
    },
    "en": {
        "lang_name": "🇬🇧 English",
        "welcome": (
            "👋 <b>Hello, {name}!</b>\n\n"
            "Welcome to <b>Testlar BOR</b> — an interactive Uzbek school curriculum "
            "quiz bot for Grades 1 through 11!\n\n"
            "📌 Current settings: <b>Grade {grade}</b> | Difficulty: <b>{difficulty}</b>\n"
            "Pick an option below or send /test to begin."
        ),
        "menu_title": "🏠 <b>Main Menu</b>\nChoose a section:",
        "btn_start_test": "📝 Start Test",
        "btn_random": "🎲 Random Quiz",
        "btn_daily": "📅 Daily Quiz",
        "btn_subjects": "📚 Subjects",
        "btn_classes": "🏫 Grades (1–11)",
        "btn_mistakes": "❌ Mistakes",
        "btn_stats": "📊 Statistics",
        "btn_leaderboard": "🏆 Leaderboard",
        "btn_profile": "👤 Profile",
        "btn_settings": "⚙️ Settings",
        "btn_help": "❓ Help",
        "btn_cancel": "🚫 Cancel",
        "btn_back_menu": "🏠 Main Menu",
        "diff_easy": "🟢 Easy",
        "diff_medium": "🟡 Medium",
        "diff_hard": "🔴 Hard",
        "diff_mixed": "🔀 Mixed",
        "choose_subject": "📚 <b>Select a subject:</b>",
        "choose_grade": "🏫 <b>Select a grade (1–11):</b>",
        "choose_difficulty": "🎯 <b>Select difficulty level:</b>",
        "choose_q_count": "🔢 <b>How many questions?</b>",
        "all_subjects": "🌐 All subjects",
        "all_grades": "🏫 All grades",
        "quiz_started": "🚀 <b>Quiz started!</b>\n📌 Mode: {mode}\nQuestions: <b>{total}</b>.",
        "quiz_fallback_note": "ℹ️ Added nearby grade/difficulty questions to reach the requested count.",
        "no_questions": "😔 No questions found in this filter yet. Try another subject or grade.",
        "answer_correct": "✅ <b>Correct!</b> (+{pts} pts)",
        "answer_wrong": "❌ <b>Wrong!</b> Correct answer: <b>{correct}</b>",
        "explanation_prefix": "💡 <i>Explanation:</i> {explanation}",
        "quiz_finished": (
            "🏁 <b>Quiz finished!</b>\n\n"
            "📌 Mode: <b>{mode}</b>\n"
            "✅ Correct answers: <b>{correct} / {total}</b> ({pct}%)\n"
            "⭐ Points earned: <b>+{earned} XP</b>{bonus_text}\n"
            "⏱ Duration: <b>{duration}</b>\n"
            "🔥 Daily streak: <b>{streak} days</b>"
        ),
        "bonus_line": " (including +{bonus} bonus!)",
        "unlocked_achievements": "\n\n🎉 <b>New achievements unlocked:</b>\n{items}",
        "no_mistakes": "🎉 Great job! You have no unresolved mistakes.",
        "no_history": "📭 You have not completed any quizzes yet. Use /test to begin!",
        "stats_card": (
            "📊 <b>Personal Statistics</b>\n\n"
            "📝 Tests completed: <b>{tests}</b>\n"
            "❓ Total questions: <b>{questions}</b>\n"
            "✅ Correct answers: <b>{correct}</b> ({accuracy}%)\n"
            "🏆 Best score: <b>{best_pct}%</b>\n"
            "⭐ Total points: <b>{points} XP</b>\n"
            "🔥 Current streak: <b>{streak} days</b> (Best: {best_streak} days)\n"
            "❌ Unresolved mistakes: <b>{mistakes}</b>"
        ),
        "profile_card": (
            "👤 <b>User Profile</b>\n\n"
            "🆔 ID: <code>{user_id}</code>\n"
            "📛 Name: <b>{name}</b>\n"
            "🎖 Level: <b>{level}</b>\n"
            "🏫 Grade: <b>Grade {grade}</b>\n"
            "🎯 Difficulty: <b>{difficulty}</b>\n"
            "🌐 Language: <b>{lang}</b>\n"
            "⭐ Total points: <b>{points} XP</b>\n"
            "🏅 Achievements: <b>{ach_count}/{ach_total}</b>\n"
            "📅 Joined: <b>{joined}</b>"
        ),
        "on": "Enabled ✅",
        "off": "Disabled ❌",

"cancelled": "🚫 Action cancelled. Returned to the main menu.",
        "nothing_to_cancel": "ℹ️ There is no active process to cancel.",
        "choose_language": "🌐 <b>Select interface language:</b>",
        "language_updated": "✅ Language updated to: <b>{lang}</b>",
        "admin_denied": "⛔ This section is for administrators only.",
        "mode_test": "Custom Test",
        "mode_random": "Random Quiz",
        "mode_subject": "Subject Quiz",
        "mode_class": "Grade Quiz",
        "mode_daily": "Daily Quiz",
        "mode_retry": "Mistake Review",
    },
}

ACHIEVEMENT_LABELS: dict[str, dict[str, tuple[str, str]]] = {
    "uz": {
        "first_test": ("Birinchi qadam", "1 ta testni yakunlash"),
        "five_tests": ("Faol o‘quvchi", "5 ta testni yakunlash"),
        "ten_tests": ("Bilim ishqibozi", "10 ta testni yakunlash"),
        "twenty_five_tests": ("Test ustasi", "25 ta testni yakunlash"),
        "perfect_score": ("Mukammal natija", "5+ savollik testda 100% olish"),
        "streak_3": ("3 kunlik intizom", "Ketma-ket 3 kun test yechish"),
        "streak_7": ("Haftalik qahramon", "Ketma-ket 7 kun test yechish"),
        "daily_hero": ("Kunlik chempion", "Kunlik testni bajarish"),
        "mistake_fixer": ("Xatolar ustasi", "/retry da 3 ta xatoni tuzatish"),
        "points_500": ("500 XP marrasi", "Jami 500 ball to‘plash"),
        "points_1500": ("Akademik daraja", "Jami 1500 ball to‘plash"),
        "multi_subject": ("Keng dunyoqarash", "Kamida 5 ta fandan to‘g‘ri javob berish"),
    },
    "en": {
        "first_test": ("First Step", "Complete 1 quiz"),
        "five_tests": ("Active Learner", "Complete 5 quizzes"),
        "ten_tests": ("Knowledge Seeker", "Complete 10 quizzes"),
        "twenty_five_tests": ("Quiz Master", "Complete 25 quizzes"),
        "perfect_score": ("Perfect Score", "Score 100% on a 5+ question quiz"),
        "streak_3": ("3-Day Streak", "Practice 3 days in a row"),
        "streak_7": ("Weekly Hero", "Practice 7 days in a row"),
        "daily_hero": ("Daily Champion", "Complete a daily challenge"),
        "mistake_fixer": ("Mistake Fixer", "Resolve 3 mistakes in /retry"),
        "points_500": ("500 XP Club", "Earn 500 total points"),
        "points_1500": ("Academic Tier", "Earn 1500 total points"),
        "multi_subject": ("Well-Rounded", "Answer correctly in 5+ subjects"),
    },
}


def t(lang: str, key: str, **kwargs: Any) -> str:
    lang_dict = TRANSLATIONS.get(lang, TRANSLATIONS["uz"])
    template = lang_dict.get(key) or TRANSLATIONS["uz"].get(key, key)
    return template.format(**kwargs) if kwargs else template


def difficulty_label(lang: str, difficulty: str) -> str:
    mapping = {
        "easy": "diff_easy",
        "medium": "diff_medium",
        "hard": "diff_hard",
        "mixed": "diff_mixed",
    }
    return t(lang, mapping.get(difficulty, "diff_mixed"))


def language_name(lang: str) -> str:
    return TRANSLATIONS.get(lang, TRANSLATIONS["uz"]).get("lang_name", "🇺🇿 O‘zbekcha (Lotin)")


def achievement_text(lang: str, key: str) -> tuple[str, str]:
    labels = ACHIEVEMENT_LABELS.get(lang, ACHIEVEMENT_LABELS["uz"])
    return labels.get(key, ACHIEVEMENT_LABELS["uz"].get(key, (key, "")))


def escape_html(text: Any) -> str:
    return html.escape(str(text), quote=False)


def progress_bar(current: int, total: int, length: int = 10) -> str:
    if total <= 0:
        return "⬜" * length
    ratio = max(0.0, min(1.0, current / total))
    filled = round(ratio * length)
    return "🟩" * filled + "⬜" * (length - filled)


def calculate_level(points: int, lang: str = "uz") -> str:
    if points >= 2000:
        return "👑 Akademik" if lang != "en" else "👑 Academic"
    if points >= 1000:
        return "🎓 Professor"
    if points >= 500:
        return "🏅 Bilimdon" if lang != "en" else "🏅 Scholar"
    if points >= 150:
        return "📘 Izlanuvchi" if lang != "en" else "📘 Explorer"
    return "🌱 Boshlovchi" if lang != "en" else "🌱 Beginner"

def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    mins, secs = divmod(seconds, 60)
    return f"{secs} s" if mins == 0 else f"{mins} daq {secs} s"


def format_question_message(
    question: dict[str, Any], index: int, total: int, lang: str = "uz"
) -> str:
    diff = difficulty_label(lang, question["difficulty"])
    bar = progress_bar(index + 1, total, length=8)
    return (
        f"❓ <b>Savol {index + 1} / {total}</b>  {bar}\n"
        f"📚 {escape_html(question['subject'])}  |  🏫 {question['grade']}-sinf  |  {diff}\n\n"
        f"<b>{escape_html(question['question_text'])}</b>\n\n"
        f"<b>A)</b> {escape_html(question['option_a'])}\n"
        f"<b>B)</b> {escape_html(question['option_b'])}\n"
        f"<b>C)</b> {escape_html(question['option_c'])}\n"
        f"<b>D)</b> {escape_html(question['option_d'])}"
    )


# ==============================================================================
# 4. SQLITE DATABASE & REPOSITORY
# ==============================================================================

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    full_name TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'uz',
    grade INTEGER NOT NULL DEFAULT 7 CHECK (grade BETWEEN 1 AND 11),
    preferred_difficulty TEXT NOT NULL DEFAULT 'mixed' CHECK (preferred_difficulty IN ('easy', 'medium', 'hard', 'mixed')),
    questions_per_test INTEGER NOT NULL DEFAULT 5 CHECK (questions_per_test IN (5, 10, 15)),
    show_explanation INTEGER NOT NULL DEFAULT 1 CHECK (show_explanation IN (0, 1)),
    daily_reminder INTEGER NOT NULL DEFAULT 1 CHECK (daily_reminder IN (0, 1)),
    total_points INTEGER NOT NULL DEFAULT 0,
    total_tests INTEGER NOT NULL DEFAULT 0,
    total_questions INTEGER NOT NULL DEFAULT 0,
    total_correct INTEGER NOT NULL DEFAULT 0,
    best_score_pct REAL NOT NULL DEFAULT 0.0,
    current_streak INTEGER NOT NULL DEFAULT 0,
    best_streak INTEGER NOT NULL DEFAULT 0,
    last_activity_date TEXT,
    is_admin INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1)),
    is_banned INTEGER NOT NULL DEFAULT 0 CHECK (is_banned IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject TEXT NOT NULL,
    grade INTEGER NOT NULL CHECK (grade BETWEEN 1 AND 11),
    difficulty TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    question_text TEXT NOT NULL,
    option_a TEXT NOT NULL,
    option_b TEXT NOT NULL,
    option_c TEXT NOT NULL,
    option_d TEXT NOT NULL,
    correct_option TEXT NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
    explanation TEXT NOT NULL DEFAULT '',
    created_by INTEGER,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_questions_filter
    ON questions(subject, grade, difficulty, is_active);

CREATE TABLE IF NOT EXISTS quiz_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    mode TEXT NOT NULL CHECK (mode IN ('test', 'random', 'subject', 'class', 'daily', 'retry')),
    subject TEXT,
    grade INTEGER,
    difficulty TEXT NOT NULL DEFAULT 'mixed',
    total_questions INTEGER NOT NULL,
    correct_count INTEGER NOT NULL DEFAULT 0,
    points_earned INTEGER NOT NULL DEFAULT 0,
    score_pct REAL NOT NULL DEFAULT 0.0,
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'completed', 'cancelled')),
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_quiz_sessions_user
    ON quiz_sessions(user_id, status, started_at DESC);

CREATE TABLE IF NOT EXISTS user_answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES quiz_sessions(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    selected_option TEXT NOT NULL CHECK (selected_option IN ('A', 'B', 'C', 'D')),
    is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    answered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_answers_user
    ON user_answers(user_id, is_correct);

CREATE TABLE IF NOT EXISTS mistakes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    last_wrong_option TEXT NOT NULL CHECK (last_wrong_option IN ('A', 'B', 'C', 'D')),
    wrong_count INTEGER NOT NULL DEFAULT 1,
    resolved INTEGER NOT NULL DEFAULT 0 CHECK (resolved IN (0, 1)),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, question_id)
);

CREATE TABLE IF NOT EXISTS daily_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    attempt_date TEXT NOT NULL,
    session_id INTEGER REFERENCES quiz_sessions(id) ON DELETE SET NULL,
    score INTEGER NOT NULL DEFAULT 0,
    total_questions INTEGER NOT NULL DEFAULT 0,
    points_earned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, attempt_date)
);

CREATE TABLE IF NOT EXISTS user_achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    achievement_key TEXT NOT NULL,
    unlocked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, achievement_key)
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'replied', 'closed')),
    admin_reply TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    replied_at TEXT
);
"""

POINTS_BY_DIFFICULTY = {"easy": 10, "medium": 15, "hard": 25}


def today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class Database:
    def init(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.commit()
        await self.seed_initial_questions()

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected.")
        return self._conn

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def seed_initial_questions(self) -> int:
        cursor = await self.conn.execute("SELECT COUNT(*) AS cnt FROM questions")
        row = await cursor.fetchone()
        if row and int(row["cnt"]) > 0:
            return 0
        await self.conn.executemany(
            """
            INSERT INTO questions (
                subject, grade, difficulty, question_text,
                option_a, option_b, option_c, option_d,
                correct_option, explanation, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,

[
                (
                    q["subject"], q["grade"], q["difficulty"], q["question_text"],
                    q["option_a"], q["option_b"], q["option_c"], q["option_d"],
                    q["correct_option"], q["explanation"],
                )
                for q in INITIAL_QUESTIONS
            ],
        )
        await self.conn.commit()
        return len(INITIAL_QUESTIONS)


class BotRepository:
    def init(self, conn: aiosqlite.Connection, admin_ids: tuple[int, ...] = ()) -> None:
        self.conn = conn
        self.admin_ids = set(admin_ids)

    async def ensure_user(
        self, user_id: int, full_name: str, username: str | None = None, default_language: str = "uz"
    ) -> dict[str, Any]:
        is_env_admin = 1 if user_id in self.admin_ids else 0
        existing = await self.get_user(user_id)
        if existing is None:
            await self.conn.execute(
                "INSERT INTO users (user_id, username, full_name, language, is_admin) VALUES (?, ?, ?, ?, ?)",
                (user_id, username, full_name or "Foydalanuvchi", default_language, is_env_admin),
            )
            await self.conn.commit()
        else:
            await self.conn.execute(
                """
                UPDATE users
                SET username = ?,
                    full_name = ?,
                    is_admin = CASE WHEN ? = 1 THEN 1 ELSE is_admin END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
                """,
                (username, full_name or existing["full_name"], is_env_admin, user_id),
            )
            await self.conn.commit()
        user = await self.get_user(user_id)
        assert user is not None
        return user

    async def get_user(self, user_id: int) -> dict[str, Any] | None:
        cursor = await self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def is_admin(self, user_id: int) -> bool:
        if user_id in self.admin_ids:
            return True
        user = await self.get_user(user_id)
        return bool(user and user["is_admin"] == 1)

    async def update_user_field(self, user_id: int, field: str, value: Any) -> None:
        allowed_fields = {
            "language", "grade", "preferred_difficulty",
            "questions_per_test", "show_explanation", "daily_reminder",
        }
        if field not in allowed_fields:
            raise ValueError(f"Unsupported user field: {field}")
        await self.conn.execute(
            f"UPDATE users SET {field} = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (value, user_id),
        )
        await self.conn.commit()

    async def count_questions(self) -> int:
        cursor = await self.conn.execute("SELECT COUNT(*) AS cnt FROM questions WHERE is_active = 1")
        row = await cursor.fetchone()
        return int(row["cnt"]) if row else 0

    async def get_subject_counts(self) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT subject, COUNT(*) AS cnt FROM questions WHERE is_active = 1 GROUP BY subject ORDER BY cnt DESC, subject ASC"
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_grade_counts(self) -> dict[int, int]:
        cursor = await self.conn.execute(
            "SELECT grade, COUNT(*) AS cnt FROM questions WHERE is_active = 1 GROUP BY grade ORDER BY grade ASC"
        )
        return {int(r["grade"]): int(r["cnt"]) for r in await cursor.fetchall()}

    async def get_subjects_for_grade(self, grade: int) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT subject, COUNT(*) AS cnt FROM questions WHERE is_active = 1 AND grade = ? GROUP BY subject ORDER BY cnt DESC, subject ASC",
            (grade,),
        )
        return [dict(r) for r in await cursor.fetchall()]

async def get_questions_for_quiz(
        self, *, limit: int = 5, subject: str | None = None, grade: int | None = None, difficulty: str | None = None
    ) -> tuple[list[dict[str, Any]], bool]:
        collected: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        used_fallback = False

        async def _fetch(sub: str | None, gr: int | None, diff: str | None, need: int) -> None:
            if need <= 0:
                return
            clauses = ["is_active = 1"]
            params: list[Any] = []
            if sub:
                clauses.append("subject = ?")
                params.append(sub)
            if gr is not None:
                clauses.append("grade = ?")
                params.append(gr)
            if diff and diff != "mixed":
                clauses.append("difficulty = ?")
                params.append(diff)
            if seen_ids:
                placeholders = ",".join("?" for _ in seen_ids)
                clauses.append(f"id NOT IN ({placeholders})")
                params.extend(sorted(seen_ids))
            where_sql = " AND ".join(clauses)
            params.append(need)
            cursor = await self.conn.execute(
                f"SELECT * FROM questions WHERE {where_sql} ORDER BY RANDOM() LIMIT ?",
                params,
            )
            for row in await cursor.fetchall():
                item = dict(row)
                collected.append(item)
                seen_ids.add(int(item["id"]))

        await _fetch(subject, grade, difficulty, limit)
        if len(collected) < limit and difficulty and difficulty != "mixed":
            used_fallback = True
            await _fetch(subject, grade, None, limit - len(collected))
        if len(collected) < limit and grade is not None and subject is not None:
            used_fallback = True
            await _fetch(subject, None, difficulty, limit - len(collected))
            if len(collected) < limit:
                await _fetch(subject, None, None, limit - len(collected))
        if len(collected) < limit and grade is not None:
            used_fallback = True
            await _fetch(None, grade, None, limit - len(collected))
        if len(collected) < limit:
            used_fallback = True
            await _fetch(None, None, None, limit - len(collected))
        return collected, used_fallback

    async def get_daily_questions(self, limit: int = 5, target_date: str | None = None) -> list[dict[str, Any]]:
        day = target_date or today_str()
        cursor = await self.conn.execute("SELECT * FROM questions WHERE is_active = 1 ORDER BY id ASC")
        all_questions = [dict(r) for r in await cursor.fetchall()]
        scored = sorted(
            all_questions,
            key=lambda q: hashlib.sha256(f"{day}:{q['id']}".encode("utf-8")).hexdigest(),
        )
        return scored[:limit]

    async def add_question(
        self, *, subject: str, grade: int, difficulty: str, question_text: str,
        option_a: str, option_b: str, option_c: str, option_d: str,
        correct_option: str, explanation: str, created_by: int | None = None
    ) -> int:
        cursor = await self.conn.execute(
            """
            INSERT INTO questions (
                subject, grade, difficulty, question_text,
                option_a, option_b, option_c, option_d,
                correct_option, explanation, created_by, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (subject, grade, difficulty, question_text, option_a, option_b, option_c, option_d, correct_option.upper(), explanation, created_by),
        )
        await self.conn.commit()
        return int(cursor.lastrowid)

    async def list_questions(self, limit: int = 10, offset: int = 0) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT * FROM questions WHERE is_active = 1 ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
        return [dict(r) for r in await cursor.fetchall()]

async def delete_question(self, question_id: int) -> bool:
        cursor = await self.conn.execute(
            "UPDATE questions SET is_active = 0 WHERE id = ? AND is_active = 1",
            (question_id,),
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def create_quiz_session(
        self, *, user_id: int, mode: str, total_questions: int,
        subject: str | None = None, grade: int | None = None, difficulty: str = "mixed"
    ) -> int:
        cursor = await self.conn.execute(
            "INSERT INTO quiz_sessions (user_id, mode, subject, grade, difficulty, total_questions, status) VALUES (?, ?, ?, ?, ?, ?, 'in_progress')",
            (user_id, mode, subject, grade, difficulty, total_questions),
        )
        await self.conn.commit()
        return int(cursor.lastrowid)

    async def record_answer(
        self, *, session_id: int, user_id: int, question: dict[str, Any], selected_option: str, mode: str
    ) -> tuple[bool, int]:
        selected = selected_option.upper()
        is_correct = selected == question["correct_option"]
        q_id = int(question["id"])
        await self.conn.execute(
            "INSERT INTO user_answers (session_id, user_id, question_id, selected_option, is_correct) VALUES (?, ?, ?, ?, ?)",
            (session_id, user_id, q_id, selected, 1 if is_correct else 0),
        )
        points = 0
        if is_correct:
            points = POINTS_BY_DIFFICULTY.get(question["difficulty"], 10)
            if mode == "retry":
                points += 5
                await self.conn.execute(
                    "UPDATE mistakes SET resolved = 1, updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND question_id = ?",
                    (user_id, q_id),
                )
        else:
            await self.conn.execute(
                """
                INSERT INTO mistakes (user_id, question_id, last_wrong_option, wrong_count, resolved)
                VALUES (?, ?, ?, 1, 0)
                ON CONFLICT(user_id, question_id) DO UPDATE SET
                    last_wrong_option = excluded.last_wrong_option,
                    wrong_count = mistakes.wrong_count + 1,
                    resolved = 0,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, q_id, selected),
            )
        await self.conn.commit()
        return is_correct, points

    async def complete_quiz_session(
        self, *, session_id: int, user_id: int, mode: str, total_questions: int,
        correct_count: int, raw_points: int, duration_seconds: int
    ) -> dict[str, Any]:
        score_pct = round((correct_count / total_questions) * 100, 1) if total_questions > 0 else 0.0
        bonus = (20 if total_questions >= 5 and correct_count == total_questions else 0) + (25 if mode == "daily" else 0)
        total_earned = raw_points + bonus

        await self.conn.execute(
            """
            UPDATE quiz_sessions
            SET correct_count = ?, points_earned = ?, score_pct = ?,
                duration_seconds = ?, status = 'completed', completed_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (correct_count, total_earned, score_pct, max(0, duration_seconds), session_id),
        )

        user = await self.get_user(user_id)
        today = today_str()
        yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        current_streak = int(user["current_streak"]) if user else 0
        best_streak = int(user["best_streak"]) if user else 0
        last_date = user["last_activity_date"] if user else None

        if last_date == today:
            new_streak = max(1, current_streak)
        elif last_date == yesterday:
            new_streak = current_streak + 1
        else:
            new_streak = 1
        new_best_streak = max(best_streak, new_streak)

await self.conn.execute(
            """
            UPDATE users
            SET total_points = total_points + ?, total_tests = total_tests + 1,
                total_questions = total_questions + ?, total_correct = total_correct + ?,
                best_score_pct = MAX(best_score_pct, ?), current_streak = ?, best_streak = ?,
                last_activity_date = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (total_earned, total_questions, correct_count, score_pct, new_streak, new_best_streak, today, user_id),
        )

        if mode == "daily":
            await self.conn.execute(
                "INSERT OR IGNORE INTO daily_attempts (user_id, attempt_date, session_id, score, total_questions, points_earned) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, today, session_id, correct_count, total_questions, total_earned),
            )
        await self.conn.commit()
        newly_unlocked = await self.evaluate_and_unlock_achievements(
            user_id=user_id, last_score_pct=score_pct, last_total_questions=total_questions, last_mode=mode
        )
        return {
            "session_id": session_id,
            "score_pct": score_pct,
            "bonus_points": bonus,
            "total_earned": total_earned,
            "new_streak": new_streak,
            "newly_unlocked": newly_unlocked,
        }

    async def cancel_quiz_session(self, session_id: int) -> None:
        await self.conn.execute(
            "UPDATE quiz_sessions SET status = 'cancelled', completed_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'in_progress'",
            (session_id,),
        )
        await self.conn.commit()

    async def get_daily_attempt(self, user_id: int, target_date: str | None = None) -> dict[str, Any] | None:
        day = target_date or today_str()
        cursor = await self.conn.execute(
            "SELECT * FROM daily_attempts WHERE user_id = ? AND attempt_date = ?",
            (user_id, day),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def count_unresolved_mistakes(self, user_id: int) -> int:
        cursor = await self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM mistakes m JOIN questions q ON q.id = m.question_id WHERE m.user_id = ? AND m.resolved = 0 AND q.is_active = 1",
            (user_id,),
        )
        row = await cursor.fetchone()
        return int(row["cnt"]) if row else 0

    async def get_user_mistakes(self, user_id: int, limit: int = 10, offset: int = 0) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT m.id AS mistake_id, m.last_wrong_option, m.wrong_count, m.updated_at, q.* FROM mistakes m JOIN questions q ON q.id = m.question_id WHERE m.user_id = ? AND m.resolved = 0 AND q.is_active = 1 ORDER BY m.updated_at DESC LIMIT ? OFFSET ?",
            (user_id, limit, offset),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_mistake_questions_for_retry(self, user_id: int, limit: int = 10) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT q.* FROM mistakes m JOIN questions q ON q.id = m.question_id WHERE m.user_id = ? AND m.resolved = 0 AND q.is_active = 1 ORDER BY m.wrong_count DESC, m.updated_at DESC LIMIT ?",
            (user_id, limit),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_last_completed_session_questions(self, user_id: int) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT id FROM quiz_sessions WHERE user_id = ? AND status = 'completed' ORDER BY id DESC LIMIT 1",
            (user_id,),
        )
        row = await cursor.fetchone()
        if not row:
            return []

q_cursor = await self.conn.execute(
            "SELECT q.* FROM user_answers ua JOIN questions q ON q.id = ua.question_id WHERE ua.session_id = ? AND q.is_active = 1 ORDER BY ua.id ASC",
            (int(row["id"]),),
        )
        return [dict(r) for r in await q_cursor.fetchall()]

    async def get_recent_sessions(self, user_id: int, limit: int = 10, offset: int = 0) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT * FROM quiz_sessions WHERE user_id = ? AND status = 'completed' ORDER BY id DESC LIMIT ? OFFSET ?",
            (user_id, limit, offset),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def count_completed_sessions(self, user_id: int) -> int:
        cursor = await self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM quiz_sessions WHERE user_id = ? AND status = 'completed'",
            (user_id,),
        )
        row = await cursor.fetchone()
        return int(row["cnt"]) if row else 0

    async def get_user_subject_stats(self, user_id: int) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT q.subject, COUNT(*) AS answered, SUM(ua.is_correct) AS correct FROM user_answers ua JOIN questions q ON q.id = ua.question_id WHERE ua.user_id = ? GROUP BY q.subject ORDER BY answered DESC, q.subject ASC",
            (user_id,),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_user_grade_progress(self, user_id: int) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT q.grade, COUNT(DISTINCT q.id) AS total_in_grade, COUNT(DISTINCT CASE WHEN ua.is_correct = 1 THEN q.id END) AS mastered FROM questions q LEFT JOIN user_answers ua ON ua.question_id = q.id AND ua.user_id = ? WHERE q.is_active = 1 GROUP BY q.grade ORDER BY q.grade ASC",
            (user_id,),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_leaderboard(self, limit: int = 10, grade: int | None = None) -> list[dict[str, Any]]:
        if grade is not None:
            cursor = await self.conn.execute(
                "SELECT user_id, username, full_name, grade, total_points, total_tests, total_correct, total_questions FROM users WHERE is_banned = 0 AND grade = ? AND total_tests > 0 ORDER BY total_points DESC, total_correct DESC, total_tests DESC LIMIT ?",
                (grade, limit),
            )
        else:
            cursor = await self.conn.execute(
                "SELECT user_id, username, full_name, grade, total_points, total_tests, total_correct, total_questions FROM users WHERE is_banned = 0 AND total_tests > 0 ORDER BY total_points DESC, total_correct DESC, total_tests DESC LIMIT ?",
                (limit,),
            )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_user_rank(self, user_id: int) -> tuple[int | None, int]:
        user = await self.get_user(user_id)
        total_row = await (await self.conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE is_banned = 0 AND total_tests > 0")).fetchone()
        total_ranked = int(total_row["cnt"]) if total_row else 0
        if not user or user["total_tests"] == 0:
            return None, total_ranked
        rank_row = await (
            await self.conn.execute(
                "SELECT COUNT(*) + 1 AS rank FROM users WHERE is_banned = 0 AND total_tests > 0 AND (total_points > ? OR (total_points = ? AND total_correct > ?))",
                (user["total_points"], user["total_points"], user["total_correct"]),
            )
        ).fetchone()
        return (int(rank_row["rank"]) if rank_row else None), total_ranked

    async def get_user_achievements(self, user_id: int) -> set[str]:
        cursor = await self.conn.execute("SELECT achievement_key FROM user_achievements WHERE user_id = ?", (user_id,))
        return {str(r["achievement_key"]) for r in await cursor.fetchall()}

async def count_resolved_mistakes(self, user_id: int) -> int:
        row = await (await self.conn.execute("SELECT COUNT(*) AS cnt FROM mistakes WHERE user_id = ? AND resolved = 1", (user_id,))).fetchone()
        return int(row["cnt"]) if row else 0

    async def count_correct_subjects(self, user_id: int) -> int:
        row = await (
            await self.conn.execute(
                "SELECT COUNT(DISTINCT q.subject) AS cnt FROM user_answers ua JOIN questions q ON q.id = ua.question_id WHERE ua.user_id = ? AND ua.is_correct = 1",
                (user_id,),
            )
        ).fetchone()
        return int(row["cnt"]) if row else 0

    async def evaluate_and_unlock_achievements(
        self, *, user_id: int, last_score_pct: float = 0.0, last_total_questions: int = 0, last_mode: str = "test"
    ) -> list[str]:
        user = await self.get_user(user_id)
        if not user:
            return []
        unlocked = await self.get_user_achievements(user_id)
        resolved_mistakes = await self.count_resolved_mistakes(user_id)
        correct_subjects = await self.count_correct_subjects(user_id)

        candidates: list[str] = []
        if user["total_tests"] >= 1:
            candidates.append("first_test")
        if user["total_tests"] >= 5:
            candidates.append("five_tests")
        if user["total_tests"] >= 10:
            candidates.append("ten_tests")
        if user["total_tests"] >= 25:
            candidates.append("twenty_five_tests")
        if last_total_questions >= 5 and last_score_pct >= 100.0:
            candidates.append("perfect_score")
        if user["best_streak"] >= 3:
            candidates.append("streak_3")
        if user["best_streak"] >= 7:
            candidates.append("streak_7")
        if last_mode == "daily":
            candidates.append("daily_hero")
        if resolved_mistakes >= 3:
            candidates.append("mistake_fixer")
        if user["total_points"] >= 500:
            candidates.append("points_500")
        if user["total_points"] >= 1500:
            candidates.append("points_1500")
        if correct_subjects >= 5:
            candidates.append("multi_subject")

        newly_unlocked: list[str] = []
        valid_keys = {item["key"] for item in ACHIEVEMENT_DEFS}
        for key in candidates:
            if key in valid_keys and key not in unlocked:
                await self.conn.execute(
                    "INSERT OR IGNORE INTO user_achievements (user_id, achievement_key) VALUES (?, ?)",
                    (user_id, key),
                )
                newly_unlocked.append(key)
        if newly_unlocked:
            await self.conn.commit()
        return newly_unlocked

    async def create_feedback(self, user_id: int, message: str) -> int:
        cursor = await self.conn.execute(
            "INSERT INTO feedback (user_id, message, status) VALUES (?, ?, 'open')",
            (user_id, message.strip()),
        )
        await self.conn.commit()
        return int(cursor.lastrowid)

    async def get_open_feedback(self, limit: int = 10) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT f.*, u.full_name, u.username FROM feedback f JOIN users u ON u.user_id = f.user_id WHERE f.status = 'open' ORDER BY f.id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_feedback_by_id(self, feedback_id: int) -> dict[str, Any] | None:
        cursor = await self.conn.execute(
            "SELECT f.*, u.full_name, u.username FROM feedback f JOIN users u ON u.user_id = f.user_id WHERE f.id = ?",
            (feedback_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def reply_feedback(self, feedback_id: int, reply_text: str) -> None:
        await self.conn.execute(
            "UPDATE feedback SET status = 'replied', admin_reply = ?, replied_at = CURRENT_TIMESTAMP WHERE id = ?",
            (reply_text.strip(), feedback_id),
        )
        await self.conn.commit()

async def get_admin_overview(self) -> dict[str, int]:
        today = today_str()
        queries = {
            "total_users": ("SELECT COUNT(*) AS cnt FROM users", ()),
            "active_today": ("SELECT COUNT(*) AS cnt FROM users WHERE last_activity_date = ?", (today,)),
            "total_questions": ("SELECT COUNT(*) AS cnt FROM questions WHERE is_active = 1", ()),
            "completed_tests": ("SELECT COUNT(*) AS cnt FROM quiz_sessions WHERE status = 'completed'", ()),
            "open_feedback": ("SELECT COUNT(*) AS cnt FROM feedback WHERE status = 'open'", ()),
        }
        stats: dict[str, int] = {}
        for key, (sql, params) in queries.items():
            row = await (await self.conn.execute(sql, params)).fetchone()
            stats[key] = int(row["cnt"]) if row else 0
        return stats

    async def get_all_active_user_ids(self) -> list[int]:
        cursor = await self.conn.execute("SELECT user_id FROM users WHERE is_banned = 0")
        return [int(r["user_id"]) for r in await cursor.fetchall()]


# ==============================================================================
# 5. FSM STATES & KEYBOARDS
# ==============================================================================

class QuizStates(StatesGroup):
    choosing_subject = State()
    choosing_grade = State()
    choosing_difficulty = State()
    choosing_count = State()
    in_quiz = State()


class FeedbackStates(StatesGroup):
    waiting_message = State()


class AdminAddQuestionStates(StatesGroup):
    subject = State()
    grade = State()
    difficulty = State()
    question_text = State()
    option_a = State()
    option_b = State()
    option_c = State()
    option_d = State()
    correct_option = State()
    explanation = State()


class AdminBroadcastStates(StatesGroup):
    waiting_text = State()
    confirm = State()


class AdminReplyFeedbackStates(StatesGroup):
    waiting_reply = State()


class AdminDeleteQuestionStates(StatesGroup):
    waiting_id = State()


class MenuCB(CallbackData, prefix="menu"):
    action: str


class SubjectCB(CallbackData, prefix="subj"):
    subject: str
    flow: str = "test"


class GradeCB(CallbackData, prefix="grd"):
    grade: int
    flow: str = "test"


class DifficultyCB(CallbackData, prefix="diff"):
    level: str
    flow: str = "test"


class CountCB(CallbackData, prefix="cnt"):
    count: int
    flow: str = "test"


class AnswerCB(CallbackData, prefix="ans"):
    session_id: int
    q_index: int
    option: str


class HistoryCB(CallbackData, prefix="hist"):
    page: int


class MistakesCB(CallbackData, prefix="mist"):
    action: str
    page: int = 0


class LeaderboardCB(CallbackData, prefix="lb"):
    grade: int


class SettingsCB(CallbackData, prefix="set"):
    action: str


class LangCB(CallbackData, prefix="lng"):
    code: str


class AdminCB(CallbackData, prefix="adm"):
    action: str
    target_id: int = 0


def main_reply_keyboard(lang: str = "uz") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_start_test")), KeyboardButton(text=t(lang, "btn_random"))],
            [KeyboardButton(text=t(lang, "btn_daily")), KeyboardButton(text=t(lang, "btn_subjects"))],
            [KeyboardButton(text=t(lang, "btn_classes")), KeyboardButton(text=t(lang, "btn_mistakes"))],
            [KeyboardButton(text=t(lang, "btn_stats")), KeyboardButton(text=t(lang, "btn_leaderboard"))],
            [KeyboardButton(text=t(lang, "btn_profile")), KeyboardButton(text=t(lang, "btn_settings"))],
            [KeyboardButton(text=t(lang, "btn_help"))],
        ],
        resize_keyboard=True,
        input_field_placeholder="Buyruq yoki bo‘limni tanlang...",
    )


def main_inline_menu(lang: str = "uz") -> InlineKeyboardMarkup:

builder = InlineKeyboardBuilder()
    for key, act in (
        ("btn_start_test", "test"), ("btn_random", "random"),
        ("btn_daily", "daily"), ("btn_subjects", "subjects"),
        ("btn_classes", "classes"), ("btn_mistakes", "mistakes"),
        ("btn_stats", "stats"), ("btn_leaderboard", "leaderboard"),
        ("btn_profile", "profile"), ("btn_settings", "settings"),
    ):
        builder.button(text=t(lang, key), callback_data=MenuCB(action=act))
    builder.adjust(2)
    return builder.as_markup()


def subjects_keyboard(
    lang: str = "uz", flow: str = "test", subject_counts: dict[str, int] | None = None, include_all: bool = True
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if include_all:
        builder.button(text=t(lang, "all_subjects"), callback_data=SubjectCB(subject="ALL", flow=flow))
    for sub in SUBJECTS:
        cnt = subject_counts.get(sub) if subject_counts else None
        label = f"📘 {sub} ({cnt})" if cnt is not None else f"📘 {sub}"
        builder.button(text=label, callback_data=SubjectCB(subject=sub, flow=flow))
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def grades_keyboard(
    lang: str = "uz", flow: str = "test", grade_counts: dict[int, int] | None = None, include_all: bool = True
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for grade in range(1, 12):
        cnt = grade_counts.get(grade) if grade_counts else None
        label = f"{grade}-sinf ({cnt})" if cnt is not None else f"{grade}-sinf"
        builder.button(text=label, callback_data=GradeCB(grade=grade, flow=flow))
    builder.adjust(3)
    extra_row: list[InlineKeyboardButton] = []
    if include_all:
        extra_row.append(InlineKeyboardButton(text=t(lang, "all_grades"), callback_data=GradeCB(grade=0, flow=flow).pack()))
    extra_row.append(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    builder.row(*extra_row)
    return builder.as_markup()


def difficulty_keyboard(lang: str = "uz", flow: str = "test") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for code in ("easy", "medium", "hard", "mixed"):
        builder.button(text=difficulty_label(lang, code), callback_data=DifficultyCB(level=code, flow=flow))
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def question_count_keyboard(lang: str = "uz", flow: str = "test") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for count in (5, 10, 15):
        builder.button(text=f"{count} ta savol", callback_data=CountCB(count=count, flow=flow))
    builder.adjust(3)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def quiz_answer_keyboard(session_id: int, q_index: int, question: dict[str, Any], lang: str = "uz") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for opt, field in (("A", "option_a"), ("B", "option_b"), ("C", "option_c"), ("D", "option_d")):
        short_text = str(question[field])
        if len(short_text) > 34:
            short_text = short_text[:31] + "..."
        builder.button(text=f"{opt}) {short_text}", callback_data=AnswerCB(session_id=session_id, q_index=q_index, option=opt))
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_cancel"), callback_data=MenuCB(action="cancel_quiz").pack()))
    return builder.as_markup()


def post_quiz_keyboard(lang: str = "uz", unresolved_mistakes: int = 0) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

builder.button(text="📝 Yangi test", callback_data=MenuCB(action="test"))
    builder.button(text="🎲 Tasodifiy test", callback_data=MenuCB(action="random"))
    if unresolved_mistakes > 0:
        builder.button(text=f"🛠 Xatolarni tuzatish ({unresolved_mistakes})", callback_data=MistakesCB(action="retry", page=0))
    builder.button(text=t(lang, "btn_stats"), callback_data=MenuCB(action="stats"))
    builder.button(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home"))
    builder.adjust(2)
    return builder.as_markup()


def grade_detail_keyboard(grade: int, subjects: list[dict[str, Any]], lang: str = "uz") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=f"🚀 {grade}-sinf aralash test", callback_data=GradeCB(grade=grade, flow="quick_start"))
    for item in subjects:
        builder.button(text=f"📘 {item['subject']} ({item['cnt']})", callback_data=SubjectCB(subject=item["subject"], flow=f"grade_{grade}"))
    builder.adjust(1, 2)
    builder.row(
        InlineKeyboardButton(text="⬅️ Sinflar", callback_data=MenuCB(action="classes").pack()),
        InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()),
    )
    return builder.as_markup()


def history_pagination_keyboard(page: int, total_pages: int, lang: str = "uz") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=HistoryCB(page=page - 1).pack()))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=HistoryCB(page=page + 1).pack()))
    if nav:
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def mistakes_keyboard(page: int, total_pages: int, has_mistakes: bool, lang: str = "uz") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if has_mistakes:
        builder.button(text="🛠 Xatolar bo‘yicha test (/retry)", callback_data=MistakesCB(action="retry", page=0))
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=MistakesCB(action="page", page=page - 1).pack()))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=MistakesCB(action="page", page=page + 1).pack()))
    if nav:
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def leaderboard_keyboard(user_grade: int, active_grade: int, lang: str = "uz") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="• 🌐 Umumiy" if active_grade == 0 else "🌐 Umumiy", callback_data=LeaderboardCB(grade=0))
    builder.button(text=f"• 🏫 {user_grade}-sinf" if active_grade == user_grade else f"🏫 {user_grade}-sinf", callback_data=LeaderboardCB(grade=user_grade))
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def settings_keyboard(user: dict[str, Any], lang: str = "uz") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    expl_icon = "✅" if user["show_explanation"] else "❌"
    rem_icon = "✅" if user["daily_reminder"] else "❌"
    builder.button(text=f"🏫 Sinfni o‘zgartirish ({user['grade']}-sinf)", callback_data=SettingsCB(action="grade"))
    builder.button(text="🎯 Standart qiyinlik", callback_data=SettingsCB(action="difficulty"))
    builder.button(text=f"🔢 Savollar soni ({user['questions_per_test']})", callback_data=SettingsCB(action="count"))

builder.button(text=f"💡 Izoh ko‘rsatish: {expl_icon}", callback_data=SettingsCB(action="toggle_expl"))
    builder.button(text=f"🔔 Kunlik eslatma: {rem_icon}", callback_data=SettingsCB(action="toggle_rem"))
    builder.button(text="🌐 Tilni o‘zgartirish", callback_data=SettingsCB(action="language"))
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def language_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🇺🇿 O‘zbekcha (Lotin)", callback_data=LangCB(code="uz"))
    builder.button(text="🇺🇿 Ўзбекча (Кирилл)", callback_data=LangCB(code="uz_cyrl"))
    builder.button(text="🇬🇧 English", callback_data=LangCB(code="en"))
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text=t(lang, "btn_back_menu"), callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def admin_menu_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Savol qo‘shish", callback_data=AdminCB(action="add_q"))
    builder.button(text="📋 Savollar ro‘yxati", callback_data=AdminCB(action="list_q"))
    builder.button(text="🗑 Savol o‘chirish", callback_data=AdminCB(action="del_q"))
    builder.button(text="💬 Murojaatlar", callback_data=AdminCB(action="feedbacks"))
    builder.button(text="📢 Hammaga xabar", callback_data=AdminCB(action="broadcast"))
    builder.button(text="🔄 Yangilash", callback_data=AdminCB(action="refresh"))
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text="🏠 Asosiy menyu", callback_data=MenuCB(action="home").pack()))
    return builder.as_markup()


def admin_feedback_keyboard(feedbacks: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for fb in feedbacks:
        builder.button(text=f"↩️ Javob berish #{fb['id']} ({fb['full_name'][:15]})", callback_data=AdminCB(action="reply_fb", target_id=int(fb["id"])))
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text="⬅️ Admin panel", callback_data=AdminCB(action="refresh").pack()))
    return builder.as_markup()


def admin_broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Ha, yuborish", callback_data=AdminCB(action="confirm_broadcast"))
    builder.button(text="🚫 Bekor qilish", callback_data=AdminCB(action="cancel_admin"))
    builder.adjust(2)
    return builder.as_markup()


# ==============================================================================
# 6. MIDDLEWARE & ADMIN FILTER
# ==============================================================================

class UserContextMiddleware(BaseMiddleware):
    def init(self, repo: BotRepository, default_language: str = "uz") -> None:
        self.repo = repo
        self.default_language = default_language

    async def call(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        data["repo"] = self.repo
        if tg_user is not None:
            user = await self.repo.ensure_user(
                user_id=tg_user.id, full_name=tg_user.full_name,
                username=tg_user.username, default_language=self.default_language,
            )
            data["user"] = user
            data["lang"] = user["language"]
            data["is_admin"] = await self.repo.is_admin(tg_user.id)
        else:
            data["user"] = None
            data["lang"] = self.default_language
            data["is_admin"] = False
        return await handler(event, data)


class AdminFilter(BaseFilter):
    async def call(self, event: Message | CallbackQuery, is_admin: bool = False) -> bool:
        return is_admin

# ==============================================================================
# 7. ROUTERS & HANDLERS
# ==============================================================================

common_router = Router(name="common")
quiz_router = Router(name="quiz")
history_router = Router(name="history")
settings_router = Router(name="settings")
admin_router = Router(name="admin")

PAGE_SIZE = 5


async def _edit_or_send(target: Message | CallbackQuery, text: str, reply_markup: Any = None) -> None:
    if isinstance(target, CallbackQuery) and target.message is not None:
        try:
            await target.message.edit_text(text, reply_markup=reply_markup)
        except Exception:
            await target.message.answer(text, reply_markup=reply_markup)
        await target.answer()
    elif isinstance(target, Message):
        await target.answer(text, reply_markup=reply_markup)


def _all_button_texts(key: str) -> set[str]:
    return {lang_map[key] for lang_map in TRANSLATIONS.values() if key in lang_map}


# --- QUIZ ENGINE ---

async def launch_quiz(
    target: Message | CallbackQuery, state: FSMContext, repo: BotRepository,
    user: dict[str, Any], lang: str, *, mode: str, questions: list[dict[str, Any]],
    subject: str | None = None, grade: int | None = None, difficulty: str = "mixed",
    used_fallback: bool = False, intro_override: str | None = None,
) -> None:
    if not questions:
        await state.clear()
        await _edit_or_send(target, t(lang, "no_questions"), reply_markup=main_inline_menu(lang))
        return

    prev_data = await state.get_data()
    if prev_data.get("session_id"):
        await repo.cancel_quiz_session(int(prev_data["session_id"]))

    session_id = await repo.create_quiz_session(
        user_id=int(user["user_id"]), mode=mode, total_questions=len(questions),
        subject=subject, grade=grade, difficulty=difficulty,
    )
    await state.set_state(QuizStates.in_quiz)
    await state.set_data({
        "session_id": session_id, "mode": mode, "questions": questions,
        "index": 0, "correct_count": 0, "raw_points": 0, "started_ts": time.monotonic(),
    })

    intro_text = intro_override or t(lang, "quiz_started", mode=t(lang, f"mode_{mode}"), total=len(questions))
    if used_fallback:
        intro_text += f"\n{t(lang, 'quiz_fallback_note')}"

    msg_obj = target.message if isinstance(target, CallbackQuery) else target
    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await target.answer()

    assert msg_obj is not None
    await msg_obj.answer(intro_text)
    first_q = questions[0]
    await msg_obj.answer(
        format_question_message(first_q, 0, len(questions), lang),
        reply_markup=quiz_answer_keyboard(session_id, 0, first_q, lang),
    )


async def start_test_wizard(target: Message | CallbackQuery, state: FSMContext, repo: BotRepository, lang: str) -> None:
    await state.set_state(QuizStates.choosing_subject)
    counts = {row["subject"]: int(row["cnt"]) for row in await repo.get_subject_counts()}
    await _edit_or_send(target, t(lang, "choose_subject"), reply_markup=subjects_keyboard(lang, flow="test", subject_counts=counts, include_all=True))


@quiz_router.message(Command("test"))
async def cmd_test(message: Message, state: FSMContext, repo: BotRepository, lang: str) -> None:
    await start_test_wizard(message, state, repo, lang)


@quiz_router.callback_query(SubjectCB.filter(F.flow == "test"))
async def cb_test_subject(callback: CallbackQuery, callback_data: SubjectCB, state: FSMContext, repo: BotRepository, lang: str) -> None:
    await state.update_data(chosen_subject=None if callback_data.subject == "ALL" else callback_data.subject)
    await state.set_state(QuizStates.choosing_grade)
    await _edit_or_send(callback, t(lang, "choose_grade"), reply_markup=grades_keyboard(lang, flow="test", grade_counts=await repo.get_grade_counts(), include_all=True))

@quiz_router.callback_query(GradeCB.filter(F.flow == "test"))
async def cb_test_grade(callback: CallbackQuery, callback_data: GradeCB, state: FSMContext, lang: str) -> None:
    await state.update_data(chosen_grade=None if callback_data.grade == 0 else callback_data.grade)
    await state.set_state(QuizStates.choosing_difficulty)
    await _edit_or_send(callback, t(lang, "choose_difficulty"), reply_markup=difficulty_keyboard(lang, flow="test"))


@quiz_router.callback_query(DifficultyCB.filter(F.flow == "test"))
async def cb_test_difficulty(callback: CallbackQuery, callback_data: DifficultyCB, state: FSMContext, lang: str) -> None:
    await state.update_data(chosen_difficulty=callback_data.level)
    await state.set_state(QuizStates.choosing_count)
    await _edit_or_send(callback, t(lang, "choose_q_count"), reply_markup=question_count_keyboard(lang, flow="test"))


@quiz_router.callback_query(CountCB.filter(F.flow == "test"))
async def cb_test_count(callback: CallbackQuery, callback_data: CountCB, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    fsm_data = await state.get_data()
    subject = fsm_data.get("chosen_subject")
    grade = fsm_data.get("chosen_grade")
    difficulty = fsm_data.get("chosen_difficulty", user["preferred_difficulty"])
    questions, used_fallback = await repo.get_questions_for_quiz(limit=callback_data.count, subject=subject, grade=grade, difficulty=difficulty)
    await launch_quiz(callback, state, repo, user, lang, mode="test", questions=questions, subject=subject, grade=grade, difficulty=difficulty, used_fallback=used_fallback)


async def start_random_quiz(target: Message | CallbackQuery, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    questions, used_fallback = await repo.get_questions_for_quiz(limit=int(user["questions_per_test"]), difficulty=user["preferred_difficulty"])
    await launch_quiz(target, state, repo, user, lang, mode="random", questions=questions, difficulty=user["preferred_difficulty"], used_fallback=used_fallback)


@quiz_router.message(Command("random"))
async def cmd_random(message: Message, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await start_random_quiz(message, state, repo, user, lang)


async def show_subjects_menu(target: Message | CallbackQuery, repo: BotRepository, lang: str) -> None:
    counts = {row["subject"]: int(row["cnt"]) for row in await repo.get_subject_counts()}
    await _edit_or_send(target, t(lang, "choose_subject"), reply_markup=subjects_keyboard(lang, flow="browse", subject_counts=counts, include_all=False))


@quiz_router.message(Command("subjects"))
async def cmd_subjects(message: Message, repo: BotRepository, lang: str) -> None:
    await show_subjects_menu(message, repo, lang)


@quiz_router.callback_query(SubjectCB.filter(F.flow == "browse"))
async def cb_browse_subject(callback: CallbackQuery, callback_data: SubjectCB, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    questions, used_fallback = await repo.get_questions_for_quiz(limit=int(user["questions_per_test"]), subject=callback_data.subject, difficulty=user["preferred_difficulty"])
    await launch_quiz(callback, state, repo, user, lang, mode="subject", questions=questions, subject=callback_data.subject, difficulty=user["preferred_difficulty"], used_fallback=used_fallback)


async def show_classes_menu(target: Message | CallbackQuery, repo: BotRepository, lang: str) -> None:
    await _edit_or_send(target, t(lang, "choose_grade"), reply_markup=grades_keyboard(lang, flow="browse", grade_counts=await repo.get_grade_counts(), include_all=False))


@quiz_router.message(Command("classes"))
async def cmd_classes(message: Message, repo: BotRepository, lang: str) -> None:
    await show_classes_menu(message, repo, lang)

@quiz_router.callback_query(GradeCB.filter(F.flow == "browse"))
async def cb_browse_grade(callback: CallbackQuery, callback_data: GradeCB, repo: BotRepository, lang: str) -> None:
    subjects = await repo.get_subjects_for_grade(callback_data.grade)
    await _edit_or_send(callback, t(lang, "grade_overview", grade=callback_data.grade, count=sum(int(s["cnt"]) for s in subjects)), reply_markup=grade_detail_keyboard(callback_data.grade, subjects, lang))


@quiz_router.callback_query(GradeCB.filter(F.flow == "quick_start"))
async def cb_grade_quickstart(callback: CallbackQuery, callback_data: GradeCB, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    questions, used_fallback = await repo.get_questions_for_quiz(limit=int(user["questions_per_test"]), grade=callback_data.grade, difficulty=user["preferred_difficulty"])
    await launch_quiz(callback, state, repo, user, lang, mode="class", questions=questions, grade=callback_data.grade, difficulty=user["preferred_difficulty"], used_fallback=used_fallback)


@quiz_router.callback_query(SubjectCB.filter(F.flow.startswith("grade_")))
async def cb_grade_subject_start(callback: CallbackQuery, callback_data: SubjectCB, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    grade = int(callback_data.flow.split("_", 1)[1])
    questions, used_fallback = await repo.get_questions_for_quiz(limit=int(user["questions_per_test"]), subject=callback_data.subject, grade=grade, difficulty=user["preferred_difficulty"])
    await launch_quiz(callback, state, repo, user, lang, mode="class", questions=questions, subject=callback_data.subject, grade=grade, difficulty=user["preferred_difficulty"], used_fallback=used_fallback)


@quiz_router.message(Command("difficulty"))
async def cmd_difficulty(message: Message, lang: str) -> None:
    await _edit_or_send(message, t(lang, "choose_difficulty"), reply_markup=difficulty_keyboard(lang, flow="save_default"))


@quiz_router.callback_query(DifficultyCB.filter(F.flow == "save_default"))
async def cb_save_default_difficulty(callback: CallbackQuery, callback_data: DifficultyCB, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await repo.update_user_field(int(user["user_id"]), "preferred_difficulty", callback_data.level)
    await _edit_or_send(callback, t(lang, "difficulty_saved", difficulty=difficulty_label(lang, callback_data.level)), reply_markup=main_inline_menu(lang))


async def start_daily_quiz(target: Message | CallbackQuery, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    today = today_str()
    existing = await repo.get_daily_attempt(int(user["user_id"]), today)
    if existing is not None:
        await _edit_or_send(target, t(lang, "daily_already_done", score=existing["score"], total=existing["total_questions"], points=existing["points_earned"]), reply_markup=main_inline_menu(lang))
        return
    questions = await repo.get_daily_questions(limit=5, target_date=today)
    await launch_quiz(target, state, repo, user, lang, mode="daily", questions=questions, intro_override=t(lang, "daily_intro", today=today, total=len(questions)))


@quiz_router.message(Command("daily"))
async def cmd_daily(message: Message, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await start_daily_quiz(message, state, repo, user, lang)


async def start_retry_quiz(target: Message | CallbackQuery, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    user_id = int(user["user_id"])
    questions = await repo.get_mistake_questions_for_retry(user_id, limit=10)
    if questions:
        intro = t(lang, "retry_from_mistakes", count=len(questions))
    else:
        questions = await repo.get_last_completed_session_questions(user_id)

if not questions:
            await _edit_or_send(target, t(lang, "no_mistakes"), reply_markup=main_inline_menu(lang))
            return
        intro = t(lang, "retry_from_last")
    await launch_quiz(target, state, repo, user, lang, mode="retry", questions=questions, intro_override=intro)


@quiz_router.message(Command("retry"))
async def cmd_retry(message: Message, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await start_retry_quiz(message, state, repo, user, lang)


@quiz_router.callback_query(MistakesCB.filter(F.action == "retry"))
async def cb_retry_mistakes(callback: CallbackQuery, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await start_retry_quiz(callback, state, repo, user, lang)


@quiz_router.callback_query(QuizStates.in_quiz, AnswerCB.filter())
async def cb_quiz_answer(callback: CallbackQuery, callback_data: AnswerCB, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    fsm_data = await state.get_data()
    session_id = fsm_data.get("session_id")
    questions: list[dict[str, Any]] = fsm_data.get("questions", [])
    index = int(fsm_data.get("index", 0))
    if session_id != callback_data.session_id or index != callback_data.q_index or index >= len(questions):
        await callback.answer("Bu savol allaqachon yakunlangan.")
        return

    question = questions[index]
    mode = str(fsm_data.get("mode", "test"))
    user_id = int(user["user_id"])
    is_correct, points = await repo.record_answer(
        session_id=int(session_id), user_id=user_id, question=question, selected_option=callback_data.option, mode=mode
    )
    correct_count = int(fsm_data.get("correct_count", 0)) + (1 if is_correct else 0)
    raw_points = int(fsm_data.get("raw_points", 0)) + points

    correct_opt = question["correct_option"]
    correct_text = question[f"option_{correct_opt.lower()}"]
    verdict = t(lang, "answer_correct", pts=points) if is_correct else t(lang, "answer_wrong", correct=f"{correct_opt}) {escape_html(correct_text)}")
    if user["show_explanation"] and question.get("explanation"):
        verdict += "\n" + t(lang, "explanation_prefix", explanation=escape_html(question["explanation"]))

    if callback.message is not None:
        try:
            await callback.message.edit_text(f"{format_question_message(question, index, len(questions), lang)}\n\n{verdict}", reply_markup=None)
        except Exception:
            pass
    await callback.answer("✅ To‘g‘ri!" if is_correct else "❌ Noto‘g‘ri")

    next_index = index + 1
    if next_index < len(questions):
        await state.update_data(index=next_index, correct_count=correct_count, raw_points=raw_points)
        next_q = questions[next_index]
        assert callback.message is not None
        await callback.message.answer(
            format_question_message(next_q, next_index, len(questions), lang),
            reply_markup=quiz_answer_keyboard(int(session_id), next_index, next_q, lang),
        )
        return

    duration = int(time.monotonic() - float(fsm_data.get("started_ts", time.monotonic())))
    summary = await repo.complete_quiz_session(
        session_id=int(session_id), user_id=user_id, mode=mode,
        total_questions=len(questions), correct_count=correct_count, raw_points=raw_points, duration_seconds=duration,
    )
    await state.clear()
    bonus_text = t(lang, "bonus_line", bonus=summary["bonus_points"]) if summary["bonus_points"] > 0 else ""
    finish_text = t(
        lang, "quiz_finished", mode=t(lang, f"mode_{mode}"), correct=correct_count, total=len(questions),
        pct=summary["score_pct"], earned=summary["total_earned"], bonus_text=bonus_text,
        duration=format_duration(duration), streak=summary["new_streak"],
    )
    if summary["newly_unlocked"]:
        ach_lines = [f"🏅 <b>{escape_html(achievement_text(lang, k)[0])}</b> — {escape_html(achievement_text(lang, k)[1])}" for k in summary["newly_unlocked"]]
        finish_text += t(lang, "unlocked_achievements", items="\n".join(ach_lines))

assert callback.message is not None
    await callback.message.answer(finish_text, reply_markup=post_quiz_keyboard(lang, await repo.count_unresolved_mistakes(user_id)))


@quiz_router.callback_query(AnswerCB.filter())
async def cb_quiz_answer_expired(callback: CallbackQuery) -> None:
    await callback.answer("Bu test sessiyasi yakunlangan. /test orqali yangi test boshlang.", show_alert=True)


@quiz_router.callback_query(MenuCB.filter(F.action == "cancel_quiz"))
async def cb_cancel_quiz(callback: CallbackQuery, state: FSMContext, repo: BotRepository, lang: str) -> None:
    fsm_data = await state.get_data()
    if fsm_data.get("session_id"):
        await repo.cancel_quiz_session(int(fsm_data["session_id"]))
    await state.clear()
    await _edit_or_send(callback, t(lang, "cancelled"), reply_markup=main_inline_menu(lang))


# --- HISTORY, RESULTS, MISTAKES, STATS, PROFILE, LEADERBOARD, ACHIEVEMENTS, PROGRESS ---

async def show_results(target: Message | CallbackQuery, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    sessions = await repo.get_recent_sessions(int(user["user_id"]), limit=5)
    if not sessions:
        await _edit_or_send(target, t(lang, "no_history"), reply_markup=main_inline_menu(lang))
        return
    lines = [t(lang, "results_header")]
    for idx, s in enumerate(sessions, start=1):
        mode_label = t(lang, f"mode_{s['mode']}")
        sub_info = f" • {escape_html(s['subject'])}" if s["subject"] else ""
        grd_info = f" • {s['grade']}-sinf" if s["grade"] else ""
        lines.append(
            f"<b>{idx}. {mode_label}</b>{sub_info}{grd_info}\n"
            f"   ✅ {s['correct_count']}/{s['total_questions']} ({s['score_pct']}%) | ⭐ +{s['points_earned']} XP | ⏱ {format_duration(s['duration_seconds'])}"
        )
    await _edit_or_send(target, "\n".join(lines), reply_markup=main_inline_menu(lang))


@history_router.message(Command("results"))
async def cmd_results(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_results(message, repo, user, lang)


async def show_history(target: Message | CallbackQuery, repo: BotRepository, user: dict[str, Any], lang: str, page: int = 0) -> None:
    user_id = int(user["user_id"])
    total = await repo.count_completed_sessions(user_id)
    if total == 0:
        await _edit_or_send(target, t(lang, "no_history"), reply_markup=main_inline_menu(lang))
        return
    total_pages = max(1, math.ceil(total / PAGE_SIZE))
    page = max(0, min(page, total_pages - 1))
    sessions = await repo.get_recent_sessions(user_id, limit=PAGE_SIZE, offset=page * PAGE_SIZE)
    lines = [t(lang, "history_header", page=page + 1, pages=total_pages)]
    for s in sessions:
        mode_label = t(lang, f"mode_{s['mode']}")
        sub_info = f" ({escape_html(s['subject'])})" if s["subject"] else ""
        lines.append(f"📅 <code>{str(s['completed_at'] or s['started_at'])[:16]}</code> — <b>{mode_label}</b>{sub_info}\n   Natija: <b>{s['correct_count']}/{s['total_questions']}</b> ({s['score_pct']}%) | +{s['points_earned']} XP")
    await _edit_or_send(target, "\n".join(lines), reply_markup=history_pagination_keyboard(page, total_pages, lang))


@history_router.message(Command("history"))
async def cmd_history(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_history(message, repo, user, lang, page=0)


@history_router.callback_query(HistoryCB.filter())
async def cb_history_page(callback: CallbackQuery, callback_data: HistoryCB, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_history(callback, repo, user, lang, page=callback_data.page)


async def show_mistakes(target: Message | CallbackQuery, repo: BotRepository, user: dict[str, Any], lang: str, page: int = 0) -> None:

user_id = int(user["user_id"])
    total = await repo.count_unresolved_mistakes(user_id)
    if total == 0:
        await _edit_or_send(target, t(lang, "no_mistakes"), reply_markup=main_inline_menu(lang))
        return
    per_page = 3
    total_pages = max(1, math.ceil(total / per_page))
    page = max(0, min(page, total_pages - 1))
    items = await repo.get_user_mistakes(user_id, limit=per_page, offset=page * per_page)
    lines = [t(lang, "mistakes_header", total=total), ""]
    for idx, m in enumerate(items, start=page * per_page + 1):
        c_opt, w_opt = m["correct_option"], m["last_wrong_option"]
        lines.append(
            f"<b>{idx}. [{escape_html(m['subject'])} • {m['grade']}-sinf]</b>\n"
            f"❓ {escape_html(m['question_text'])}\n"
            f"❌ Sizning javob: {w_opt}) {escape_html(m[f'option_{w_opt.lower()}'])}\n"
            f"✅ To‘g‘ri javob: <b>{c_opt}) {escape_html(m[f'option_{c_opt.lower()}'])}</b>"
        )
        if m.get("explanation"):
            lines.append(f"💡 <i>{escape_html(m['explanation'])}</i>")
        lines.append("")
    await _edit_or_send(target, "\n".join(lines), reply_markup=mistakes_keyboard(page, total_pages, True, lang))


@history_router.message(Command("mistakes"))
async def cmd_mistakes(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_mistakes(message, repo, user, lang, page=0)


@history_router.callback_query(MistakesCB.filter(F.action == "page"))
async def cb_mistakes_page(callback: CallbackQuery, callback_data: MistakesCB, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_mistakes(callback, repo, user, lang, page=callback_data.page)


async def show_stats(target: Message | CallbackQuery, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    user_id = int(user["user_id"])
    total_q, total_c = int(user["total_questions"]), int(user["total_correct"])
    accuracy = round((total_c / total_q) * 100, 1) if total_q > 0 else 0.0
    text = t(
        lang, "stats_card", tests=user["total_tests"], questions=total_q, correct=total_c,
        accuracy=accuracy, best_pct=round(float(user["best_score_pct"]), 1),
        points=user["total_points"], streak=user["current_streak"],
        best_streak=user["best_streak"], mistakes=await repo.count_unresolved_mistakes(user_id),
    )
    sub_stats = await repo.get_user_subject_stats(user_id)
    if sub_stats:
        text += "\n\n📚 <b>Fanlar bo‘yicha natija:</b>\n"
        for row in sub_stats[:6]:
            ans, cor = int(row["answered"]), int(row["correct"] or 0)
            text += f"• {escape_html(row['subject'])}: {cor}/{ans} ({round((cor / ans) * 100) if ans else 0}%)\n"
    await _edit_or_send(target, text, reply_markup=main_inline_menu(lang))


@history_router.message(Command("stats"))
async def cmd_stats(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_stats(message, repo, user, lang)


async def show_profile(target: Message | CallbackQuery, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    user_id = int(user["user_id"])
    unlocked = await repo.get_user_achievements(user_id)
    await _edit_or_send(
        target,
        t(
            lang, "profile_card", user_id=user_id, name=escape_html(user["full_name"]),
            level=calculate_level(int(user["total_points"]), lang), grade=user["grade"],
            difficulty=difficulty_label(lang, user["preferred_difficulty"]), lang=language_name(lang),
            points=user["total_points"], ach_count=len(unlocked), ach_total=len(ACHIEVEMENT_DEFS),
            joined=str(user["created_at"])[:10],
        ),
        reply_markup=main_inline_menu(lang),
    )


@history_router.message(Command("profile"))
async def cmd_profile(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_profile(message, repo, user, lang)

async def show_leaderboard(target: Message | CallbackQuery, repo: BotRepository, user: dict[str, Any], lang: str, grade: int = 0) -> None:
    user_id = int(user["user_id"])
    rows = await repo.get_leaderboard(limit=10, grade=None if grade == 0 else grade)
    lines = [t(lang, "leaderboard_header", scope=f" ({grade}-sinf)" if grade else " (Umumiy)")]
    if not rows:
        lines.append(t(lang, "leaderboard_empty"))
    else:
        medals = ("🥇", "🥈", "🥉")
        for idx, r in enumerate(rows, start=1):
            prefix = medals[idx - 1] if idx <= 3 else f"{idx}."
            q_tot, q_cor = int(r["total_questions"]), int(r["total_correct"])
            acc = round((q_cor / q_tot) * 100) if q_tot > 0 else 0
            me = " 👈" if int(r["user_id"]) == user_id else ""
            lines.append(f"{prefix} <b>{escape_html(r['full_name'])}</b> ({r['grade']}-sinf) — <b>{r['total_points']} XP</b> ({acc}%){me}")
    rank, total_ranked = await repo.get_user_rank(user_id)
    lines.append(t(lang, "leaderboard_your_rank", rank=rank, total=total_ranked, points=user["total_points"]) if rank else t(lang, "leaderboard_unranked"))
    await _edit_or_send(target, "\n".join(lines), reply_markup=leaderboard_keyboard(int(user["grade"]), grade, lang))


@history_router.message(Command("leaderboard"))
async def cmd_leaderboard(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_leaderboard(message, repo, user, lang, grade=0)


@history_router.callback_query(LeaderboardCB.filter())
async def cb_leaderboard_scope(callback: CallbackQuery, callback_data: LeaderboardCB, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_leaderboard(callback, repo, user, lang, grade=callback_data.grade)


@history_router.message(Command("achievements"))
async def cmd_achievements(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    unlocked = await repo.get_user_achievements(int(user["user_id"]))
    lines = [t(lang, "achievements_header", unlocked=len(unlocked), total=len(ACHIEVEMENT_DEFS))]
    for item in ACHIEVEMENT_DEFS:
        title, desc = achievement_text(lang, item["key"])
        done = item["key"] in unlocked
        lines.append(f"{item['icon'] if done else '🔒'} <b>{escape_html(title)}</b> {'✅' if done else '—'}\n   <i>{escape_html(desc)}</i>")
    await _edit_or_send(message, "\n".join(lines), reply_markup=main_inline_menu(lang))


@history_router.message(Command("progress"))
async def cmd_progress(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    user_id = int(user["user_id"])
    lines = [t(lang, "progress_header"), "🏫 <b>Sinflar bo‘yicha o‘zlashtirish (1–11):</b>"]
    for row in await repo.get_user_grade_progress(user_id):
        tot, mast = int(row["total_in_grade"]), int(row["mastered"] or 0)
        lines.append(f"{row['grade']:>2}-sinf: {progress_bar(mast, tot, 8)} {mast}/{tot} ({round((mast / tot) * 100) if tot else 0}%)")
    sub_rows = await repo.get_user_subject_stats(user_id)
    if sub_rows:
        lines.append("\n📚 <b>Fanlar kesimida aniqlik:</b>")
        for row in sub_rows:
            ans, cor = int(row["answered"]), int(row["correct"] or 0)
            pct = round((cor / ans) * 100) if ans else 0
            lines.append(f"• {escape_html(row['subject'])}: {progress_bar(cor, ans, 8)} {pct}%")
    await _edit_or_send(message, "\n".join(lines), reply_markup=main_inline_menu(lang))


# --- SETTINGS, LANGUAGE & FEEDBACK ---

async def show_settings(target: Message | CallbackQuery, user: dict[str, Any], lang: str) -> None:
    text = t(
        lang, "settings_card", grade=user["grade"],
        difficulty=difficulty_label(lang, user["preferred_difficulty"]),
        q_count=user["questions_per_test"],
        expl=t(lang, "on") if user["show_explanation"] else t(lang, "off"),
        rem=t(lang, "on") if user["daily_reminder"] else t(lang, "off"),
        lang=language_name(lang),
    )
    await _edit_or_send(target, text, reply_markup=settings_keyboard(user, lang))

@settings_router.message(Command("settings"))
async def cmd_settings(message: Message, user: dict[str, Any], lang: str) -> None:
    await show_settings(message, user, lang)


@settings_router.callback_query(SettingsCB.filter(F.action == "grade"))
async def cb_settings_grade(callback: CallbackQuery, lang: str) -> None:
    await _edit_or_send(callback, t(lang, "choose_grade"), reply_markup=grades_keyboard(lang, flow="settings", include_all=False))


@settings_router.callback_query(GradeCB.filter(F.flow == "settings"))
async def cb_settings_grade_pick(callback: CallbackQuery, callback_data: GradeCB, repo: BotRepository, user: dict[str, Any]) -> None:
    user_id = int(user["user_id"])
    await repo.update_user_field(user_id, "grade", callback_data.grade)
    updated = await repo.get_user(user_id)
    assert updated is not None
    await show_settings(callback, updated, updated["language"])


@settings_router.callback_query(SettingsCB.filter(F.action == "difficulty"))
async def cb_settings_difficulty(callback: CallbackQuery, lang: str) -> None:
    await _edit_or_send(callback, t(lang, "choose_difficulty"), reply_markup=difficulty_keyboard(lang, flow="settings"))


@settings_router.callback_query(DifficultyCB.filter(F.flow == "settings"))
async def cb_settings_difficulty_pick(callback: CallbackQuery, callback_data: DifficultyCB, repo: BotRepository, user: dict[str, Any]) -> None:
    user_id = int(user["user_id"])
    await repo.update_user_field(user_id, "preferred_difficulty", callback_data.level)
    updated = await repo.get_user(user_id)
    assert updated is not None
    await show_settings(callback, updated, updated["language"])


@settings_router.callback_query(SettingsCB.filter(F.action == "count"))
async def cb_settings_count(callback: CallbackQuery, lang: str) -> None:
    await _edit_or_send(callback, t(lang, "choose_q_count"), reply_markup=question_count_keyboard(lang, flow="settings"))


@settings_router.callback_query(CountCB.filter(F.flow == "settings"))
async def cb_settings_count_pick(callback: CallbackQuery, callback_data: CountCB, repo: BotRepository, user: dict[str, Any]) -> None:
    user_id = int(user["user_id"])
    await repo.update_user_field(user_id, "questions_per_test", callback_data.count)
    updated = await repo.get_user(user_id)
    assert updated is not None
    await show_settings(callback, updated, updated["language"])


@settings_router.callback_query(SettingsCB.filter(F.action == "toggle_expl"))
async def cb_settings_toggle_expl(callback: CallbackQuery, repo: BotRepository, user: dict[str, Any]) -> None:
    user_id = int(user["user_id"])
    await repo.update_user_field(user_id, "show_explanation", 0 if user["show_explanation"] else 1)
    updated = await repo.get_user(user_id)
    assert updated is not None
    await show_settings(callback, updated, updated["language"])


@settings_router.callback_query(SettingsCB.filter(F.action == "toggle_rem"))
async def cb_settings_toggle_rem(callback: CallbackQuery, repo: BotRepository, user: dict[str, Any]) -> None:
    user_id = int(user["user_id"])
    await repo.update_user_field(user_id, "daily_reminder", 0 if user["daily_reminder"] else 1)
    updated = await repo.get_user(user_id)
    assert updated is not None
    await show_settings(callback, updated, updated["language"])


@settings_router.callback_query(SettingsCB.filter(F.action == "language"))
async def cb_settings_language(callback: CallbackQuery, lang: str) -> None:
    await _edit_or_send(callback, t(lang, "choose_language"), reply_markup=language_keyboard(lang))


@settings_router.message(Command("language"))
async def cmd_language(message: Message, lang: str) -> None:
    await message.answer(t(lang, "choose_language"), reply_markup=language_keyboard(lang))


@settings_router.callback_query(LangCB.filter())

async def cb_pick_language(callback: CallbackQuery, callback_data: LangCB, repo: BotRepository, user: dict[str, Any]) -> None:
    new_lang = callback_data.code if callback_data.code in {"uz", "uz_cyrl", "en"} else "uz"
    await repo.update_user_field(int(user["user_id"]), "language", new_lang)
    text = t(new_lang, "language_updated", lang=language_name(new_lang))
    if callback.message is not None:
        try:
            await callback.message.edit_text(text, reply_markup=main_inline_menu(new_lang))
        except Exception:
            await callback.message.answer(text, reply_markup=main_inline_menu(new_lang))
        await callback.message.answer(t(new_lang, "menu_title"), reply_markup=main_reply_keyboard(new_lang))
    await callback.answer()


@settings_router.message(Command("feedback"))
async def cmd_feedback(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(FeedbackStates.waiting_message)
    await message.answer(t(lang, "feedback_prompt"))


@settings_router.message(FeedbackStates.waiting_message, F.text)
async def handle_feedback_text(
    message: Message, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str, bot: Bot, config: Config
) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer(t(lang, "feedback_prompt"))
        return
    fid = await repo.create_feedback(int(user["user_id"]), text)
    await state.clear()
    await message.answer(t(lang, "feedback_saved", fid=fid), reply_markup=main_inline_menu(lang))
    notify = f"💬 <b>Yangi murojaat #{fid}</b>\n👤 {escape_html(user['full_name'])} (ID: <code>{user['user_id']}</code>)\n\n{escape_html(text)}"
    for admin_id in config.admin_ids:
        try:
            await bot.send_message(admin_id, notify)
        except Exception:
            pass


# --- ADMIN PANEL ---

async def _admin_dashboard_text(repo: BotRepository) -> str:
    stats = await repo.get_admin_overview()
    return (
        "🛡 <b>Admin Panel — Testlar BOR</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{stats['total_users']}</b>\n"
        f"🟢 Bugun faol: <b>{stats['active_today']}</b>\n"
        f"📚 Faol savollar: <b>{stats['total_questions']}</b>\n"
        f"📝 Yakunlangan testlar: <b>{stats['completed_tests']}</b>\n"
        f"💬 Ochiq murojaatlar: <b>{stats['open_feedback']}</b>"
    )


@admin_router.message(Command("admin"), AdminFilter())
async def cmd_admin(message: Message, repo: BotRepository, state: FSMContext) -> None:
    await state.clear()
    await message.answer(await _admin_dashboard_text(repo), reply_markup=admin_menu_keyboard())


@admin_router.message(Command("admin"))
async def cmd_admin_denied(message: Message, lang: str) -> None:
    await message.answer(t(lang, "admin_denied"))


@admin_router.callback_query(AdminCB.filter(F.action == "refresh"), AdminFilter())
async def cb_admin_refresh(callback: CallbackQuery, repo: BotRepository, state: FSMContext) -> None:
    await state.clear()
    await _edit_or_send(callback, await _admin_dashboard_text(repo), reply_markup=admin_menu_keyboard())


@admin_router.callback_query(AdminCB.filter(F.action == "cancel_admin"), AdminFilter())
async def cb_admin_cancel(callback: CallbackQuery, repo: BotRepository, state: FSMContext) -> None:
    await state.clear()
    await _edit_or_send(callback, await _admin_dashboard_text(repo), reply_markup=admin_menu_keyboard())


@admin_router.callback_query(AdminCB.filter(F.action == "add_q"), AdminFilter())
async def cb_admin_add_q(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(AdminAddQuestionStates.subject)
    await _edit_or_send(callback, "➕ <b>Yangi savol qo‘shish (1/10)</b>\nFanni tanlang:", reply_markup=subjects_keyboard(lang, flow="admin_add", include_all=False))

@admin_router.callback_query(SubjectCB.filter(F.flow == "admin_add"), AdminFilter())
async def cb_admin_add_subject(callback: CallbackQuery, callback_data: SubjectCB, state: FSMContext, lang: str) -> None:
    await state.update_data(subject=callback_data.subject)
    await state.set_state(AdminAddQuestionStates.grade)
    await _edit_or_send(callback, f"➕ <b>Sinfni tanlang (2/10)</b>\nFan: <b>{escape_html(callback_data.subject)}</b>", reply_markup=grades_keyboard(lang, flow="admin_add", include_all=False))


@admin_router.callback_query(GradeCB.filter(F.flow == "admin_add"), AdminFilter())
async def cb_admin_add_grade(callback: CallbackQuery, callback_data: GradeCB, state: FSMContext, lang: str) -> None:
    await state.update_data(grade=callback_data.grade)
    await state.set_state(AdminAddQuestionStates.difficulty)
    await _edit_or_send(callback, f"➕ <b>Qiyinlik darajasini tanlang (3/10)</b>\nSinf: <b>{callback_data.grade}-sinf</b>", reply_markup=difficulty_keyboard(lang, flow="admin_add"))


@admin_router.callback_query(DifficultyCB.filter(F.flow == "admin_add"), AdminFilter())
async def cb_admin_add_diff(callback: CallbackQuery, callback_data: DifficultyCB, state: FSMContext) -> None:
    await state.update_data(difficulty="medium" if callback_data.level == "mixed" else callback_data.level)
    await state.set_state(AdminAddQuestionStates.question_text)
    await _edit_or_send(callback, "➕ <b>Savol matnini yuboring (4/10):</b>\n(Bekor qilish uchun /cancel)")


@admin_router.message(AdminAddQuestionStates.question_text, AdminFilter(), F.text)
async def adm_q_text(message: Message, state: FSMContext) -> None:
    await state.update_data(question_text=(message.text or "").strip())
    await state.set_state(AdminAddQuestionStates.option_a)
    await message.answer("➕ <b>A variantini yuboring (5/10):</b>")


@admin_router.message(AdminAddQuestionStates.option_a, AdminFilter(), F.text)
async def adm_opt_a(message: Message, state: FSMContext) -> None:
    await state.update_data(option_a=(message.text or "").strip())
    await state.set_state(AdminAddQuestionStates.option_b)
    await message.answer("➕ <b>B variantini yuboring (6/10):</b>")


@admin_router.message(AdminAddQuestionStates.option_b, AdminFilter(), F.text)
async def adm_opt_b(message: Message, state: FSMContext) -> None:
    await state.update_data(option_b=(message.text or "").strip())
    await state.set_state(AdminAddQuestionStates.option_c)
    await message.answer("➕ <b>C variantini yuboring (7/10):</b>")


@admin_router.message(AdminAddQuestionStates.option_c, AdminFilter(), F.text)
async def adm_opt_c(message: Message, state: FSMContext) -> None:
    await state.update_data(option_c=(message.text or "").strip())
    await state.set_state(AdminAddQuestionStates.option_d)
    await message.answer("➕ <b>D variantini yuboring (8/10):</b>")


@admin_router.message(AdminAddQuestionStates.option_d, AdminFilter(), F.text)
async def adm_opt_d(message: Message, state: FSMContext) -> None:
    await state.update_data(option_d=(message.text or "").strip())
    await state.set_state(AdminAddQuestionStates.correct_option)
    await message.answer("➕ <b>To‘g‘ri javob harfini yuboring (9/10):</b> (A, B, C yoki D)")


@admin_router.message(AdminAddQuestionStates.correct_option, AdminFilter(), F.text)
async def adm_correct_opt(message: Message, state: FSMContext) -> None:
    choice = (message.text or "").strip().upper()
    if choice not in {"A", "B", "C", "D"}:
        await message.answer("⚠️ Faqat A, B, C yoki D harflaridan birini kiriting.")
        return
    await state.update_data(correct_option=choice)
    await state.set_state(AdminAddQuestionStates.explanation)
    await message.answer("➕ <b>Qisqa izoh yuboring (10/10):</b> (Izoh kerak bo‘lmasa <code>-</code> yuboring)")

@admin_router.message(AdminAddQuestionStates.explanation, AdminFilter(), F.text)
async def adm_explanation(message: Message, state: FSMContext, repo: BotRepository, user: dict[str, Any]) -> None:
    raw = (message.text or "").strip()
    data = await state.get_data()
    qid = await repo.add_question(
        subject=data["subject"], grade=int(data["grade"]), difficulty=data["difficulty"],
        question_text=data["question_text"], option_a=data["option_a"], option_b=data["option_b"],
        option_c=data["option_c"], option_d=data["option_d"], correct_option=data["correct_option"],
        explanation="" if raw == "-" else raw, created_by=int(user["user_id"]),
    )
    await state.clear()
    await message.answer(
        f"✅ Savol bazaga qo‘shildi! (ID: <code>{qid}</code>)\n📚 {escape_html(data['subject'])} | {data['grade']}-sinf | {difficulty_label('uz', data['difficulty'])}",
        reply_markup=admin_menu_keyboard(),
    )


@admin_router.callback_query(AdminCB.filter(F.action == "list_q"), AdminFilter())
async def cb_admin_list_q(callback: CallbackQuery, repo: BotRepository) -> None:
    lines = ["📋 <b>Oxirgi 10 ta faol savol:</b>\n"]
    for q in await repo.list_questions(limit=10):
        preview = q["question_text"][:55] + ("..." if len(q["question_text"]) > 55 else "")
        lines.append(f"<code>#{q['id']}</code> [{escape_html(q['subject'])} • {q['grade']}-sinf] ({q['correct_option']}) — {escape_html(preview)}")
    await _edit_or_send(callback, "\n".join(lines), reply_markup=admin_menu_keyboard())


@admin_router.callback_query(AdminCB.filter(F.action == "del_q"), AdminFilter())
async def cb_admin_del_q(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminDeleteQuestionStates.waiting_id)
    await _edit_or_send(callback, "🗑 O‘chirmoqchi bo‘lgan savol ID raqamini yuboring (masalan: <code>15</code>).\nBekor qilish: /cancel")


@admin_router.message(AdminDeleteQuestionStates.waiting_id, AdminFilter(), F.text)
async def adm_del_q_id(message: Message, state: FSMContext, repo: BotRepository) -> None:
    raw = (message.text or "").strip().lstrip("#")
    if not raw.isdigit():
        await message.answer("⚠️ Iltimos, faqat raqamli savol ID kiriting.")
        return
    deleted = await repo.delete_question(int(raw))
    await state.clear()
    await message.answer(f"✅ #{raw} raqamli savol o‘chirildi." if deleted else f"❌ #{raw} topilmadi.", reply_markup=admin_menu_keyboard())


@admin_router.callback_query(AdminCB.filter(F.action == "feedbacks"), AdminFilter())
async def cb_admin_feedbacks(callback: CallbackQuery, repo: BotRepository) -> None:
    items = await repo.get_open_feedback(limit=8)
    if not items:
        await _edit_or_send(callback, "💬 Ochiq murojaatlar yo‘q.", reply_markup=admin_menu_keyboard())
        return
    lines = ["💬 <b>Ochiq murojaatlar:</b>\n"]
    for fb in items:
        lines.append(f"<b>#{fb['id']}</b> | 👤 {escape_html(fb['full_name'])} (<code>{fb['user_id']}</code>)\n   {escape_html(fb['message'])}\n")
    await _edit_or_send(callback, "\n".join(lines), reply_markup=admin_feedback_keyboard(items))


@admin_router.callback_query(AdminCB.filter(F.action == "reply_fb"), AdminFilter())
async def cb_admin_reply_fb(callback: CallbackQuery, callback_data: AdminCB, state: FSMContext) -> None:
    await state.set_state(AdminReplyFeedbackStates.waiting_reply)
    await state.update_data(feedback_id=callback_data.target_id)
    await _edit_or_send(callback, f"↩️ <b>#{callback_data.target_id}</b> murojaatga javob matnini yuboring:\n(Bekor qilish: /cancel)")


@admin_router.message(AdminReplyFeedbackStates.waiting_reply, AdminFilter(), F.text)
async def adm_send_fb_reply(message: Message, state: FSMContext, repo: BotRepository, bot: Bot) -> None:
    data = await state.get_data()

fb_id = int(data["feedback_id"])
    reply_text = (message.text or "").strip()
    fb = await repo.get_feedback_by_id(fb_id)
    if not fb:
        await state.clear()
        await message.answer("❌ Murojaat topilmadi.", reply_markup=admin_menu_keyboard())
        return
    await repo.reply_feedback(fb_id, reply_text)
    await state.clear()
    try:
        await bot.send_message(int(fb["user_id"]), f"📩 <b>Murojaatingizga (#{fb_id}) admin javobi:</b>\n\n{escape_html(reply_text)}")
    except Exception:
        pass
    await message.answer(f"✅ #{fb_id} murojaatga javob yuborildi.", reply_markup=admin_menu_keyboard())


@admin_router.callback_query(AdminCB.filter(F.action == "broadcast"), AdminFilter())
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminBroadcastStates.waiting_text)
    await _edit_or_send(callback, "📢 Barcha foydalanuvchilarga yuboriladigan xabar matnini kiriting:\n(Bekor qilish: /cancel)")


@admin_router.message(AdminBroadcastStates.waiting_text, AdminFilter(), F.text)
async def adm_broadcast_preview(message: Message, state: FSMContext, repo: BotRepository) -> None:
    text = (message.text or "").strip()
    await state.update_data(broadcast_text=text)
    await state.set_state(AdminBroadcastStates.confirm)
    total = len(await repo.get_all_active_user_ids())
    await message.answer(f"📢 <b>Xabar ko‘rinishi ({total} ta foydalanuvchiga):</b>\n\n{escape_html(text)}", reply_markup=admin_broadcast_confirm_keyboard())


@admin_router.callback_query(AdminCB.filter(F.action == "confirm_broadcast"), AdminFilter())
async def cb_admin_confirm_broadcast(callback: CallbackQuery, state: FSMContext, repo: BotRepository, bot: Bot) -> None:
    text = (await state.get_data()).get("broadcast_text", "")
    await state.clear()
    sent, failed = 0, 0
    for uid in await repo.get_all_active_user_ids():
        try:
            await bot.send_message(uid, f"📢 <b>E’lon:</b>\n\n{escape_html(text)}")
            sent += 1
        except Exception:
            failed += 1
    await _edit_or_send(callback, f"✅ Xabar yuborildi!\nYuborildi: <b>{sent}</b> | Xatolik: <b>{failed}</b>", reply_markup=admin_menu_keyboard())


@admin_router.callback_query(AdminCB.filter())
async def cb_admin_denied(callback: CallbackQuery, lang: str) -> None:
    await callback.answer(t(lang, "admin_denied"), show_alert=True)


# --- COMMON COMMANDS & REPLY SHORTCUTS ---

@common_router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, repo: BotRepository, lang: str) -> None:
    current_state = await state.get_state()
    data = await state.get_data()
    if current_state is None and not data:
        await message.answer(t(lang, "nothing_to_cancel"), reply_markup=main_reply_keyboard(lang))
        return
    if data.get("session_id"):
        await repo.cancel_quiz_session(int(data["session_id"]))
    await state.clear()
    await message.answer(t(lang, "cancelled"), reply_markup=main_reply_keyboard(lang))


@common_router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, user: dict[str, Any], lang: str) -> None:
    await state.clear()
    await message.answer(
        t(lang, "welcome", name=escape_html(user["full_name"]), grade=user["grade"], difficulty=difficulty_label(lang, user["preferred_difficulty"])),
        reply_markup=main_reply_keyboard(lang),
    )
    await message.answer(t(lang, "menu_title"), reply_markup=main_inline_menu(lang))


@common_router.message(Command("menu"))
async def cmd_menu(message: Message, lang: str) -> None:
    await message.answer(t(lang, "menu_title"), reply_markup=main_inline_menu(lang))


@common_router.message(Command("help"))
async def cmd_help(message: Message, lang: str) -> None:
    await message.answer(t(lang, "help_text"), reply_markup=main_inline_menu(lang))

@common_router.message(Command("about"))
async def cmd_about(message: Message, repo: BotRepository, lang: str) -> None:
    await message.answer(t(lang, "about_text", q_count=await repo.count_questions(), s_count=len(SUBJECTS)), reply_markup=main_inline_menu(lang))


@common_router.message(F.text.in_(_all_button_texts("btn_start_test")))
async def btn_start_test(message: Message, state: FSMContext, repo: BotRepository, lang: str) -> None:
    await start_test_wizard(message, state, repo, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_random")))
async def btn_random(message: Message, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await start_random_quiz(message, state, repo, user, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_daily")))
async def btn_daily(message: Message, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await start_daily_quiz(message, state, repo, user, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_subjects")))
async def btn_subjects(message: Message, repo: BotRepository, lang: str) -> None:
    await show_subjects_menu(message, repo, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_classes")))
async def btn_classes(message: Message, repo: BotRepository, lang: str) -> None:
    await show_classes_menu(message, repo, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_mistakes")))
async def btn_mistakes(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_mistakes(message, repo, user, lang, page=0)


@common_router.message(F.text.in_(_all_button_texts("btn_stats")))
async def btn_stats(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_stats(message, repo, user, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_leaderboard")))
async def btn_leaderboard(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_leaderboard(message, repo, user, lang, grade=0)


@common_router.message(F.text.in_(_all_button_texts("btn_profile")))
async def btn_profile(message: Message, repo: BotRepository, user: dict[str, Any], lang: str) -> None:
    await show_profile(message, repo, user, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_settings")))
async def btn_settings(message: Message, user: dict[str, Any], lang: str) -> None:
    await show_settings(message, user, lang)


@common_router.message(F.text.in_(_all_button_texts("btn_help")))
async def btn_help(message: Message, lang: str) -> None:
    await message.answer(t(lang, "help_text"), reply_markup=main_inline_menu(lang))


@common_router.callback_query(MenuCB.filter(F.action != "cancel_quiz"))
async def cb_menu_action(
    callback: CallbackQuery, callback_data: MenuCB, state: FSMContext, repo: BotRepository, user: dict[str, Any], lang: str
) -> None:
    action = callback_data.action
    if action == "home":
        await _edit_or_send(callback, t(lang, "menu_title"), reply_markup=main_inline_menu(lang))
    elif action == "test":
        await start_test_wizard(callback, state, repo, lang)
    elif action == "random":
        await start_random_quiz(callback, state, repo, user, lang)
    elif action == "daily":
        await start_daily_quiz(callback, state, repo, user, lang)
    elif action == "subjects":
        await show_subjects_menu(callback, repo, lang)
    elif action == "classes":
        await show_classes_menu(callback, repo, lang)
    elif action == "mistakes":
        await show_mistakes(callback, repo, user, lang, page=0)
    elif action == "stats":
        await show_stats(callback, repo, user, lang)
    elif action == "leaderboard":
        await show_leaderboard(callback, repo, user, lang, grade=0)
    elif action == "profile":
        await show_profile(callback, repo, user, lang)
    elif action == "settings":
        await show_settings(callback, user, lang)
    else:
        await callback.answer()

# ==============================================================================
# 8. APPLICATION BOOTSTRAP & TELEGRAM POLLING
# ==============================================================================

def setup_routers() -> Router:
    root = Router(name="root")
    root.include_router(common_router)
    root.include_router(quiz_router)
    root.include_router(history_router)
    root.include_router(settings_router)
    root.include_router(admin_router)
    return root


async def register_bot_commands(bot: Bot, admin_ids: tuple[int, ...]) -> None:
    user_commands = [
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="menu", description="Asosiy menyu"),
        BotCommand(command="test", description="Test tuzib boshlash"),
        BotCommand(command="random", description="Tasodifiy tezkor test"),
        BotCommand(command="subjects", description="Fanlar ro‘yxati"),
        BotCommand(command="classes", description="Sinflar (1–11)"),
        BotCommand(command="difficulty", description="Qiyinlik darajasi"),
        BotCommand(command="daily", description="Kunlik test (+25 XP)"),
        BotCommand(command="results", description="So‘nggi natijalar"),
        BotCommand(command="history", description="Testlar tarixi"),
        BotCommand(command="mistakes", description="Xatolar ro‘yxati"),
        BotCommand(command="retry", description="Xatolar ustida ishlash"),
        BotCommand(command="stats", description="Shaxsiy statistika"),
        BotCommand(command="profile", description="Profilim"),
        BotCommand(command="leaderboard", description="Reyting jadvali"),
        BotCommand(command="achievements", description="Yutuqlar"),
        BotCommand(command="progress", description="O‘zlashtirish jarayoni"),
        BotCommand(command="settings", description="Sozlamalar"),
        BotCommand(command="language", description="Tilni o‘zgartirish"),
        BotCommand(command="feedback", description="Taklif va murojaat"),
        BotCommand(command="help", description="Yordam"),
        BotCommand(command="about", description="Bot haqida"),
        BotCommand(command="cancel", description="Amalni bekor qilish"),
    ]
    await bot.set_my_commands(user_commands)
    admin_commands = user_commands + [BotCommand(command="admin", description="Admin boshqaruv paneli")]
    for admin_id in admin_ids:
        try:
            await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=admin_id))
        except Exception:
            pass


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    config = load_config(require_token=True)
    db = Database(config.db_path)
    await db.connect()

    repo = BotRepository(db.conn, admin_ids=config.admin_ids)
    bot = Bot(token=config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp["config"] = config

    middleware = UserContextMiddleware(repo=repo, default_language=config.default_language)
    dp.message.middleware(middleware)
    dp.callback_query.middleware(middleware)
    dp.include_router(setup_routers())

    await register_bot_commands(bot, config.admin_ids)
    logging.info("Testlar BOR bot started polling...")

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await db.close()
        await bot.session.close()


async def run_check() -> None:
    config = load_config(require_token=False)
    db = Database(config.db_path)
    await db.connect()
    try:
        repo = BotRepository(db.conn, admin_ids=config.admin_ids)
        print(
            f"Testlar BOR check OK | questions={await repo.count_questions()} | "
            f"subjects={len(await repo.get_subject_counts())} | db={config.db_path}"
        )
    finally:
        await db.close()


if name == "main":
    if "--check" in sys.argv:
        asyncio.run(run_check())
    else:
        asyncio.run(main())
