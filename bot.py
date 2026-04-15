import asyncio
import sqlite3
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import logging

# ============= КОНФИГУРАЦИЯ =============
BOT_TOKEN = "8468077374:AAG4P5ww_Ae2oO8YdkArWubdpFPSLRrKW3Y"  # ← ВСТАВЬТЕ СВОЙ ТОКЕН
CHANNEL_ID = "@fgsdrfsdzgfghdsz"  # ← ВСТАВЬТЕ СВОЙ КАНАЛ
ADMIN_ID =  1164694658 # ← ВСТАВЬТЕ СВОЙ TELEGRAM ID

# ============= НАСТРОЙКА =============
logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(bot, storage=storage)

# ============= БАЗА ДАННЫХ =============
def init_db():
    conn = sqlite3.connect('referral_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            referral_count INTEGER DEFAULT 0,
            total_joined INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS invite_links (
            link_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            invite_link TEXT UNIQUE,
            link_name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active BOOLEAN DEFAULT 1
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS withdrawal_requests (
            request_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            wallet TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

# ============= КЛАВИАТУРА =============
def get_main_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=1)
    keyboard.add(
        InlineKeyboardButton("🔗 Получить реферальную ссылку", callback_data="get_link"),
        InlineKeyboardButton("📊 Моя статистика", callback_data="my_stats"),
        InlineKeyboardButton("🏆 Топ рефералов", callback_data="top_referrals"),
        InlineKeyboardButton("💰 Заявка на выплату", callback_data="withdraw_request")
    )
    return keyboard

# ============= СОСТОЯНИЯ =============
class WithdrawStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_wallet = State()

# ============= ФУНКЦИИ БД =============
def get_user_stats(user_id):
    conn = sqlite3.connect('referral_bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT referral_count, total_joined FROM users WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result if result else (0, 0)

def update_user_referrals(user_id, count_change=1):
    conn = sqlite3.connect('referral_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO users (user_id, referral_count, total_joined) 
        VALUES (?, 0, 0)
        ON CONFLICT(user_id) DO UPDATE SET 
        referral_count = referral_count + ?,
        total_joined = total_joined + 1
    ''', (user_id, count_change))
    conn.commit()
    conn.close()

def get_top_referrals(limit=10):
    conn = sqlite3.connect('referral_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT user_id, username, referral_count, total_joined 
        FROM users 
        WHERE referral_count > 0 
        ORDER BY referral_count DESC 
        LIMIT ?
    ''', (limit,))
    result = cursor.fetchall()
    conn.close()
    return result

def save_withdrawal_request(user_id, amount, wallet):
    conn = sqlite3.connect('referral_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO withdrawal_requests (user_id, amount, wallet)
        VALUES (?, ?, ?)
    ''', (user_id, amount, wallet))
    conn.commit()
    request_id = cursor.lastrowid
    conn.close()
    return request_id

# ============= ОБРАБОТЧИКИ =============
@dp.message_handler(commands=['start'])
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username or f"user_{user_id}"
    
    conn = sqlite3.connect('referral_bot.db')
    cursor = conn.cursor()
    cursor.execute('INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)', (user_id, username))
    conn.commit()
    conn.close()
    
    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n\n"
        f"Я помогу тебе приглашать друзей в канал!\n\n"
        f"Используй кнопки ниже:",
        reply_markup=get_main_keyboard()
    )

@dp.callback_query_handler(lambda c: c.data == "get_link")
async def get_referral_link(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    
    try:
        unique_link = await bot.create_chat_invite_link(
            chat_id=CHANNEL_ID,
            member_limit=1
        )
        
        bot_username = (await bot.get_me()).username
        full_link = f"https://t.me/{bot_username}?start=ref_{user_id}"
        
        await bot.send_message(
            user_id,
            f"✅ Ваша реферальная ссылка создана!\n\n"
            f"🔗 Ссылка для приглашения в канал:\n"
            f"{unique_link.invite_link}\n\n"
            f"📎 Ваша реферальная ссылка на бота:\n"
            f"{full_link}\n\n"
            f"⚠️ По каждой ссылке может вступить только 1 человек!"
        )
    except Exception as e:
        await bot.send_message(user_id, f"❌ Ошибка: {e}\nУбедитесь, что бот админ канала")
    
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data == "my_stats")
async def show_my_stats(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    referrals, total_joined = get_user_stats(user_id)
    
    await bot.send_message(
        user_id,
        f"📊 Ваша статистика:\n\n"
        f"👥 Приглашено друзей: {referrals}\n"
        f"💰 На балансе: {referrals * 100} ₽\n\n"
        f"За каждого приглашенного: 100 ₽"
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data == "top_referrals")
async def show_top_referrals(callback_query: types.CallbackQuery):
    top_users = get_top_referrals(10)
    
    if not top_users:
        await bot.send_message(callback_query.from_user.id, "🏆 Пока нет рефералов. Будь первым!")
        await bot.answer_callback_query(callback_query.id)
        return
    
    top_text = "🏆 Топ рефералов 🏆\n\n"
    medals = ["🥇", "🥈", "🥉"]
    for i, (user_id, username, count, total) in enumerate(top_users, 1):
        medal = medals[i-1] if i <= 3 else f"{i}."
        user_display = f"@{username}" if username else f"ID: {user_id}"
        top_text += f"{medal} {user_display} — {count} приглашений\n"
    
    top_text += f"\n🎁 Бонусы топ-3:\n🥇 5000 ₽\n🥈 3000 ₽\n🥉 1000 ₽"
    
    await bot.send_message(callback_query.from_user.id, top_text)
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data == "withdraw_request")
async def start_withdraw(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    referrals, _ = get_user_stats(user_id)
    
    if referrals < 5:
        await bot.send_message(user_id, f"❌ Для вывода нужно минимум 5 приглашений. У вас: {referrals}")
        await bot.answer_callback_query(callback_query.id)
        return
    
    await bot.send_message(user_id, f"💰 Введите сумму для вывода (мин. 500 ₽, макс. {referrals * 100} ₽):")
    await state.set_state(WithdrawStates.waiting_for_amount)
    await bot.answer_callback_query(callback_query.id)

@dp.message_handler(state=WithdrawStates.waiting_for_amount)
async def process_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text)
        referrals, _ = get_user_stats(message.from_user.id)
        max_amount = referrals * 100
        
        if amount < 500 or amount > max_amount:
            await message.answer(f"❌ Сумма должна быть от 500 до {max_amount} ₽")
            return
        
        await state.update_data(amount=amount)
        await message.answer("📝 Введите адрес кошелька (Qiwi, ЮMoney, карта):")
        await state.set_state(WithdrawStates.waiting_for_wallet)
    except ValueError:
        await message.answer("❌ Введите число")

@dp.message_handler(state=WithdrawStates.waiting_for_wallet)
async def process_wallet(message: types.Message, state: FSMContext):
    wallet = message.text
    user_data = await state.get_data()
    amount = user_data['amount']
    user_id = message.from_user.id
    
    request_id = save_withdrawal_request(user_id, amount, wallet)
    
    await bot.send_message(
        ADMIN_ID,
        f"🆕 Новая заявка #{request_id}\n"
        f"Пользователь: @{message.from_user.username or user_id}\n"
        f"Сумма: {amount} ₽\n"
        f"Кошелек: {wallet}"
    )
    
    await message.answer(f"✅ Заявка #{request_id} принята! Ожидайте выплаты.")
    await state.finish()

@dp.message_handler(commands=['my_requests'])
async def show_requests(message: types.Message):
    conn = sqlite3.connect('referral_bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT request_id, amount, status FROM withdrawal_requests WHERE user_id = ? ORDER BY created_at DESC', (message.from_user.id,))
    requests = cursor.fetchall()
    conn.close()
    
    if not requests:
        await message.answer("📝 У вас нет заявок")
        return
    
    text = "📋 Ваши заявки:\n"
    for req_id, amount, status in requests[:5]:
        emoji = "⏳" if status == "pending" else "✅" if status == "approved" else "❌"
        text += f"{emoji} #{req_id} - {amount} ₽ - {status}\n"
    
    await message.answer(text)

# ============= ЗАПУСК =============
async def main():
    print("🤖 Бот запущен и готов к работе!")
    await dp.start_polling()

if __name__ == "__main__":
    asyncio.run(main())