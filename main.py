import os
import random
import asyncio
import openai
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# ================= CONFIG =================

BOT_TOKEN = os.getenv("BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ADMIN_ID = int(os.getenv("ADMIN_ID"))

ADMIN_CODE = "Adm!n@860"   # 🔐 change this
openai.api_key = OPENAI_API_KEY

BAD_WORDS = [
    "sex", "nude", "fuck", "boobs", "dick",
    "pussy", "porn", "rape", "ass"
]

# ================= DATA =================
user_gender = {}
user_target = {}
user_country = {}

waiting_male = []
waiting_female = []

active_chats = {}        # user_id -> partner_id OR "AI_FEMALE"
admin_session = set()    # logged-in admins

# ================= KEYBOARDS =================
gender_kb = ReplyKeyboardMarkup(
    [["👨 Male", "👩 Female"]],
    resize_keyboard=True,
    one_time_keyboard=True
)

target_kb = ReplyKeyboardMarkup(
    [["👨 Male", "👩 Female"]],
    resize_keyboard=True,
    one_time_keyboard=True
)

country_kb = ReplyKeyboardMarkup(
    [
        ["🇮🇳 India", "🇺🇸 USA"],
        ["🇬🇧 UK", "🇦🇺 Australia"],
        ["🌍 Other"]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

# ================= HELPERS =================
def is_abusive(text: str) -> bool:
    t = text.lower()
    return any(word in t for word in BAD_WORDS)

async def admin_log(context, msg):
    await context.bot.send_message(ADMIN_ID, f"👀 {msg}")

async def ai_female_reply(user_text: str) -> str:
    prompt = f"""
You are a friendly anonymous female chatting casually.
Reply short, natural, safe, non-sexual.
User: {user_text}
"""
    try:
        res = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=40,
            temperature=0.8
        )
        return res.choices[0].message.content.strip()
    except:
        return random.choice([
            "Hmm 🙂",
            "Oh okay",
            "Tell me more",
            "That’s interesting"
        ])

async def delayed_ai_reply(uid, context, text):
    await asyncio.sleep(random.randint(5, 10))
    if active_chats.get(uid) == "AI_FEMALE":
        reply = await ai_female_reply(text)
        await context.bot.send_message(uid, reply)

# ================= USER COMMANDS =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    user_gender.pop(uid, None)
    user_target.pop(uid, None)
    user_country.pop(uid, None)

    await update.message.reply_text(
        "👋 Anonymous Chat\n\nWhat is your gender?",
        reply_markup=gender_kb
    )

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if uid in active_chats:
        partner = active_chats.pop(uid)

        if partner != "AI_FEMALE":
            active_chats.pop(partner, None)
            await context.bot.send_message(partner, "❌ Stranger left the chat.")

        await update.message.reply_text("❌ You left the chat.")
    else:
        await update.message.reply_text("You are not in a chat.")

async def next_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await stop(update, context)
    await start(update, context)

# ================= SETUP FLOW =================
async def set_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    txt = update.message.text

    if txt == "👨 Male":
        user_gender[uid] = "Male"
    elif txt == "👩 Female":
        user_gender[uid] = "Female"
    else:
        return

    await update.message.reply_text(
        "Who do you want to chat with?",
        reply_markup=target_kb
    )

async def set_target(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    txt = update.message.text

    if txt == "👨 Male":
        user_target[uid] = "Male"
    elif txt == "👩 Female":
        user_target[uid] = "Female"
    else:
        return

    await update.message.reply_text(
        "Select your country:",
        reply_markup=country_kb
    )

async def set_country(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user_country[uid] = update.message.text

    await update.message.reply_text(
        "⏳ Searching for a stranger...",
        reply_markup=ReplyKeyboardRemove()
    )

    await try_match(uid, context)

# ================= MATCHING =================
async def try_match(uid, context):
    gender = user_gender.get(uid)
    target = user_target.get(uid)

    # AI fallback: Male -> Female
    if gender == "Male" and target == "Female":
        active_chats[uid] = "AI_FEMALE"
        await context.bot.send_message(
            uid,
            f"💬 Connected with a Female from {user_country.get(uid)}"
        )
        return

    queue = waiting_female if target == "Female" else waiting_male

    if queue:
        partner = queue.pop(0)

        active_chats[uid] = partner
        active_chats[partner] = uid

        await context.bot.send_message(
            uid,
            f"💬 Connected with a {user_gender[partner]} from {user_country[partner]}"
        )
        await context.bot.send_message(
            partner,
            f"💬 Connected with a {user_gender[uid]} from {user_country[uid]}"
        )
    else:
        if gender == "Male":
            waiting_male.append(uid)
        else:
            waiting_female.append(uid)

# ================= MESSAGE HANDLER =================
async def forward(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    msg = update.message.text

    await admin_log(context, f"{uid}: {msg}")

    if is_abusive(msg):
        await update.message.reply_text("⚠️ Please keep the chat respectful.")
        return

    if uid not in active_chats:
        await update.message.reply_text("Use /start to find a chat.")
        return

    partner = active_chats[uid]

    if partner == "AI_FEMALE":
        asyncio.create_task(delayed_ai_reply(uid, context, msg))
        return

    await context.bot.send_message(partner, msg)

# ================= ADMIN =================
async def admin_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    msg = update.message.text

    if uid == ADMIN_ID and msg == f"/admin {ADMIN_CODE}":
        admin_session.add(uid)
        await update.message.reply_text("✅ Admin dashboard unlocked")

async def admin_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in admin_session:
        return

    await update.message.reply_text(
        f"""
👮 ADMIN DASHBOARD

👤 Total users: {len(user_gender)}
💬 Active chats: {len(active_chats)}
👨 Waiting males: {len(waiting_male)}
👩 Waiting females: {len(waiting_female)}
"""
    )

# ================= APP =================
app = ApplicationBuilder().token(BOT_TOKEN).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("stop", stop))
app.add_handler(CommandHandler("next", next_chat))
app.add_handler(CommandHandler("dashboard", admin_dashboard))

app.add_handler(MessageHandler(filters.Regex("^/admin "), admin_login))
app.add_handler(MessageHandler(filters.Regex("^(👨 Male|👩 Female)$"), set_gender))
app.add_handler(MessageHandler(filters.Regex("^(🇮🇳|🇺🇸|🇬🇧|🇦🇺|🌍).*"), set_country))
app.add_handler(MessageHandler(filters.Regex("^(👨 Male|👩 Female)$"), set_target))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, forward))

print("🔥 Anonymous AI Chat Bot FULLY running...")
app.run_polling()
