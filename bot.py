import asyncio
import logging
import google.generativeai as genai

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import config
import database

# Инициализация логирования и базы данных
logging.basicConfig(level=logging.INFO)
bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher()
database.init_db()

# Настройка бесплатного ИИ Google Gemini
try:
    genai.configure(api_key=config.GEMINI_API_KEY)
    # Используем модель gemini-1.5-flash (она бесплатная и быстрая)
    ai_model = genai.GenerativeModel('gemini-1.5-flash')
except Exception as e:
    logging.error(f"Ошибка настройки Gemini API: {e}")
    ai_model = None

# Состояния для диалога
class GenerationState(StatesGroup):
    waiting_for_task = State()

# --- МЕНЮ ---
def get_main_menu():
    keyboard = [
        [InlineKeyboardButton(text="🚀 Создать контент (ИИ)", callback_data="start_generation")],
        [InlineKeyboardButton(text="💼 Мой кабинет и Баланс", callback_data="profile")],
        [InlineKeyboardButton(text="🤝 Реферальная система (Заработать)", callback_data="referral")],
        [InlineKeyboardButton(text="💳 Купить PRO-доступ (Пример)", callback_data="buy_tokens")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

@dp.message(CommandStart())
async def cmd_start(message: Message):
    # Логика реферальной системы
    referrer_id = None
    args = message.text.split()
    if len(args) > 1 and args[1].startswith('ref_'):
        try:
            referrer_id = int(args[1].split('_')[1])
        except ValueError:
            pass

    # Регистрируем пользователя
    is_new = database.add_user(message.from_user.id, message.from_user.username, referrer_id)
    
    # Начисляем бонус пригласившему
    if is_new and referrer_id:
        try:
            await bot.send_message(referrer_id, "🎉 По вашей ссылке зарегистрировался новый пользователь!\nВам начислено 5 бесплатных ИИ-запросов.")
        except Exception as e:
            logging.info(f"Не удалось отправить уведомление рефоводу: {e}")

    text = (
        "👋 Добро пожаловать в ИИ-Комбайн для заработка!\n\n"
        "Я работаю на базе мощной нейросети и помогаю фрилансерам быстро выполнять заказы: "
        "писать тексты, посты, карточки товаров и сценарии.\n\n"
        "🎁 При старте вам начислено 5 бесплатных запросов."
    )
    await message.answer(text, reply_markup=get_main_menu())

@dp.callback_query(F.data == "profile")
async def profile_handler(callback: types.CallbackQuery):
    user_data = database.get_user_data(callback.from_user.id)
    text = (
        f"👤 Ваш профиль\n\n"
        f"ID: `{callback.from_user.id}`\n"
        f"🔋 Баланс ИИ-запросов: {user_data['balance']} шт.\n\n"
        f"💡 Как пополнить баланс бесплатно?\n"
        f"Приглашайте друзей через раздел 'Реферальная система'!"
    )
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=get_main_menu())

@dp.callback_query(F.data == "referral")
async def referral_handler(callback: types.CallbackQuery):
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{callback.from_user.id}"
    ref_count = database.get_referral_count(callback.from_user.id)
    
    text = (
        "🤝 Партнерская программа\n\n"
        "Зарабатывайте бесплатные запросы, рекомендуя бота!\n\n"
        f"🎁 За каждого друга вы получаете +5 запросов.\n"
        f"👥 Вы пригласили: {ref_count} чел.\n\n"
        f"🔗 Ваша уникальная ссылка:\n`{ref_link}`"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="profile")]])
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=kb)

# --- ИИ ГЕНЕРАЦИЯ (С ИСПОЛЬЗОВАНИЕМ БЕСПЛАТНОГО GOOGLE GEMINI) ---
@dp.callback_query(F.data == "start_generation")
async def start_gen_handler(callback: types.CallbackQuery, state: FSMContext):
    user_data = database.get_user_data(callback.from_user.id)
    if user_data['balance'] <= 0:
        await callback.answer("У вас закончились запросы! Пригласите друзей или пополните баланс.", show_alert=True)
        return
        
    await callback.message.edit_text(
        "📝 Опишите задачу для нейросети.\n\n"
        "Примеры:\n"
        "🔹 'Напиши продающий пост про инвестиции для Telegram'\n"
        "🔹 'Сделай SEO-описание для карточки товара: Беспроводные наушники'\n"
        "🔹 'Напиши 3 идеи для видео в TikTok про ремонт квартир'\n\n"
        "👇 Отправьте ваше ТЗ следующим сообщением:"
    )
    await state.set_state(GenerationState.waiting_for_task)

@dp.message(GenerationState.waiting_for_task)
async def process_task(message: Message, state: FSMContext):
    # Проверяем и списываем токен
    if not database.use_request(message.from_user.id):
        await message.answer("❌ У вас закончились запросы. Пригласите друзей по вашей ссылке!")
        await state.clear()
        return
        
    msg = await message.answer("⏳ Нейросеть генерирует результат... Обычно это занимает 3-5 секунд.")
    
    try:
        # Обращение к бесплатному API Gemini
        if not ai_model:
            raise Exception("API ключ Gemini не настроен или недействителен.")
            
        # Системный промпт (инструкция) для нейросети, чтобы она отвечала как профи
        prompt = (
            "Ты профессиональный копирайтер, маркетолог и помощник фрилансера. "
            "Выполни следующую задачу максимально качественно, используй форматирование, "
            "эмодзи где уместно. Задача:\n\n" + message.text
        )
        
        # Асинхронный вызов генерации (чтобы бот не зависал для других пользователей)
        response = await asyncio.to_thread(ai_model.generate_content, prompt)
        ai_text = response.text
        
        # Добавляем вотермарку бота
        bot_info = await bot.get_me()
        final_text = f"{ai_text}\n\n🤖 _Сгенерировано в_ @{bot_info.username}"
        
        # Разбиваем длинные сообщения, если ответ больше лимита Telegram (4096 символов)
        if len(final_text) > 4000:
            for x in range(0, len(final_text), 4000):
                await message.answer(final_text[x:x+4000], parse_mode="Markdown")
            await msg.delete()
        else:
            await msg.edit_text(final_text, parse_mode="Markdown")
            
    except Exception as e:
        logging.error(f"Ошибка ИИ: {e}")
        # Возвращаем токен пользователю, если произошла ошибка
        database.add_balance(message.from_user.id, 1)
        await msg.edit_text("❌ Произошла ошибка при генерации ответа. Запрос не списан. Попробуйте еще раз или измените текст.", reply_markup=get_main_menu())
        
    finally:
        await message.answer("Что делаем дальше?", reply_markup=get_main_menu())
        await state.clear()

# --- ЗАГЛУШКА ДЛЯ ПЛАТЕЖЕЙ (Если потом захотите монетизировать) ---
@dp.callback_query(F.data == "buy_tokens")
async def buy_handler(callback: types.CallbackQuery):
    if config.PAYMENT_PROVIDER_TOKEN == "YOUR_PAYMENT_PROVIDER_TOKEN_HERE":
        await callback.answer("Модуль оплаты пока отключен.", show_alert=True)
        return
        
    prices = [LabeledPrice(label="100 ИИ-запросов", amount=50000)] # 500.00 RUB
    await bot.send_invoice(
        callback.message.chat.id,
        title="Пакет: 100 запросов",
        description="Покупка 100 генераций для выполнения заказов.",
        provider_token=config.PAYMENT_PROVIDER_TOKEN,
        currency="rub",
        prices=prices,
        payload="100_tokens_payload"
    )
    await callback.answer()

@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    database.add_balance(message.from_user.id, 100)
    await message.answer("🎉 Оплата прошла успешно! Вам начислено 100 ИИ-запросов.", reply_markup=get_main_menu())

async def main():
    # Запускаем бота
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
