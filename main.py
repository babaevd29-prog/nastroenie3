import asyncio, hashlib, hmac, json, os, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from config import HIM_ID as HIM, HER_ID as HER, WEBAPP_URL
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo, MenuButtonWebApp

TOKEN = os.environ["BOT_TOKEN"]
URL = (WEBAPP_URL or os.getenv("WEBAPP_URL") or os.getenv("DOMAIN") or "").strip().rstrip("/")
if not URL:
    raise SystemExit("Нет адреса приложения: включите домен в Bothost или впишите WEBAPP_URL в config.py")
URL = "https://" + URL.split("://")[-1] + f"/?v={int(time.time())}"
TZ = timezone(timedelta(hours=int(os.getenv("TZ_OFFSET", "3"))))
DATA = Path(os.getenv("DATA_DIR", "data")); DATA.mkdir(exist_ok=True)
DB = DATA / f"db_{HER}.json"  # у каждого HER_ID своя история
db = json.loads(DB.read_text()) if DB.exists() else {"days": {}, "letter": "", "reminded": ""}
db.setdefault("wish", [{"t": t, "done": False} for t in ("🎬 Сходить в кино", "🗺 Погулять в новом месте", "🍕 Попробовать что-то вкусное")])
db.setdefault("answers", {})
bot, dp = Bot(TOKEN), Dispatcher()
QUESTIONS = ['Что сегодня вызвало у тебя улыбку?', 'Какая песня сейчас крутится в голове?', 'Как выглядит твой идеальный выходной?', 'Какое самое тёплое воспоминание из детства?', 'Куда бы сейчас улететь, если можно куда угодно?', 'Что тебя в последнее время радует в себе?', 'Какой фильм можно пересматривать бесконечно?', 'Чай или кофе, и с чем?', 'О чём ты мечтаешь, но редко говоришь?', 'Что может сделать твой вечер лучше?', 'Какое блюдо ты готов(а) есть каждый день?', 'Чему тебе хочется научиться?', 'За что ты сегодня благодарен(на)?', 'Какое время года твоё и почему?', 'Что тебя успокаивает, когда тревожно?', 'Какой подарок запомнился тебе больше всего?', 'Если бы у тебя была суперсила, то какая?', 'Что смешное с тобой было недавно?', 'Море или горы?', 'Какая мелочь всегда поднимает тебе настроение?']
MOODS = {5: "🥰 Счастлива", 4: "😊 Хорошо", 3: "😌 Так себе", 2: "🥺 Грустит", 1: "😭 Очень плохо"}
kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Заглянуть в домик 💗", web_app=WebAppInfo(url=URL))]])
today = lambda: datetime.now(TZ).strftime("%Y-%m-%d")
save = lambda: DB.write_text(json.dumps(db, ensure_ascii=False))

@dp.message(CommandStart())
async def start(m: Message):
    if m.from_user.id == HER:
        await m.answer("Привет, солнышко ☀️💗 Это место только для тебя.", reply_markup=kb)
    elif m.from_user.id == HIM:
        await m.answer("Сюда будут приходить её настроения. Напиши мне любой текст, и я передам ей как любовное письмо 💌", reply_markup=kb)

@dp.message(F.from_user.id == HIM, F.text)
async def letter(m: Message):
    db["letter"] = m.text[:1000]; save()
    try:
        await bot.send_message(HER, "💌 Тебе письмо:\n\n" + db["letter"], reply_markup=kb)
        await m.answer("Доставлено 💗")
    except Exception:
        await m.answer("Не получилось. Пусть она сначала нажмёт /start в боте.")

def user_id(init: str):
    d = dict(parse_qsl(init))
    got = d.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(d.items()))
    key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    good = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, got) or time.time() - int(d.get("auth_date", 0)) > 86400:
        return None
    uid = json.loads(d.get("user", "{}")).get("id")
    return uid if uid in (HIM, HER) else None

async def page(r):
    return web.FileResponse(Path(__file__).parent / "index.html", headers={"Cache-Control": "no-store"})

async def api(r: web.Request):
    body = await r.json()
    uid = user_id(body.get("init", ""))
    if not uid:
        return web.json_response({"error": "access"}, status=403)
    act = body.get("act")
    if uid == HIM and act == "mood" and body.get("mood") in MOODS:
        note = str(body.get("note", ""))[:500]
        word = MOODS[body["mood"]].split()[0]
        label = {5: "отличное", 4: "хорошее", 3: "так себе", 2: "грустное", 1: "очень плохое"}[body["mood"]]
        await bot.send_message(HER, f"Его настроение сегодня: {word} {label}" + (f"\n\n«{note}»" if note else ""), reply_markup=kb)
    if uid == HER and act == "mood" and body.get("mood") in MOODS:
        note = str(body.get("note", ""))[:500]
        db["days"][today()] = body["mood"]; save()
        text = f"Настроение твоей девочки сегодня: {MOODS[body['mood']]}"
        if note: text += f"\n\n«{note}»"
        if body["mood"] <= 2: text += "\n\n❗ Напиши или позвони ей, она ждёт тепла"
        await bot.send_message(HIM, text)
    elif act == "hug":
        if uid == HER:
            await bot.send_message(HIM, "🤗 Она просит обнимашки!")
        else:
            await bot.send_message(HER, "🤗 Тебя крепко обнимают!", reply_markup=kb)
    elif act == "miss":
        if uid == HER:
            await bot.send_message(HIM, "💭 Она по тебе скучает")
        else:
            await bot.send_message(HER, "💭 По тебе скучают", reply_markup=kb)
    elif act == "answer" and str(body.get("note", "")).strip():
        ans = db["answers"].setdefault(today(), {})
        if str(uid) not in ans:
            ans[str(uid)] = str(body["note"]).strip()[:500]; save()
            other = HER if uid == HIM else HIM
            text = "Открой и сравните ответы 💞" if str(other) in ans else "Ответь, и увидишь ответ 👀"
            try:
                await bot.send_message(other, "❓ Есть ответ на вопрос дня. " + text, reply_markup=kb)
            except Exception:
                pass
    elif act == "tick" and body.get("i") in range(len(db["wish"])):
        w = db["wish"][body["i"]]
        w["done"] = not w["done"]; save()
    elif act == "wish" and str(body.get("note", "")).strip() and len(db["wish"]) < 100:
        t = str(body["note"]).strip()[:100]
        db["wish"].append({"t": t, "done": False}); save()
        try:
            await bot.send_message(HER if uid == HIM else HIM, f"✨ Новое в списке «Хочу вместе»: {t}", reply_markup=kb)
        except Exception:
            pass
    elif act == "idea" and str(body.get("note", "")).strip():
        who, to = ("неё", HIM) if uid == HER else ("него", HER)
        await bot.send_message(to, f"💡 Идея от {who}:\n\n{str(body['note'])[:500]}")
    ans = db["answers"].get(today(), {})
    mine = ans.get(str(uid), "")
    theirs = ans.get(str(HER if uid == HIM else HIM), "") if mine else ""
    q = QUESTIONS[datetime.now(TZ).toordinal() % len(QUESTIONS)]
    return web.json_response({"q": q, "mine": mine, "theirs": theirs, "wish": db["wish"], "days": db["days"], "letter": db["letter"], "today": today(), "her": uid == HER})

async def remind():
    while True:
        now = datetime.now(TZ)
        if now.hour == 20 and db["reminded"] != today() and today() not in db["days"]:
            db["reminded"] = today(); save()
            try: await bot.send_message(HER, "Как прошёл твой день, солнышко? 🌙", reply_markup=kb)
            except Exception: pass
        await asyncio.sleep(60)

async def main():
    app = web.Application()
    app.router.add_get("/", page)
    app.router.add_post("/api", api)
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "3000"))).start()
    await bot.delete_webhook()
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="💗", web_app=WebAppInfo(url=URL)))
    task = asyncio.create_task(remind())
    await dp.start_polling(bot)

asyncio.run(main())
