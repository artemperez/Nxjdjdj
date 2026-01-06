import logging
import random
import asyncio
import re
import json
import requests
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton, 
    ReplyKeyboardMarkup, KeyboardButton,
    CallbackQuery, WebAppInfo
)
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
import aiosqlite

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Ваши данные
BOT_TOKEN = "8400770070:AAFahEEaffeqcI0kcMwq5QVlv0Aur1GdbA8"
OWNER_ID = 8050595279
OWNER_USERNAME = "@aurieza"
ADMIN_IDS = [OWNER_ID]

# Инициализация бота
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# Инициализация базы данных
DB_NAME = "bot_database.db"

# Состояния FSM
class UserState(StatesGroup):
    waiting_captcha = State()
    waiting_subscription = State()
    reading_rules = State()
    ai_waiting_question = State()

class AdminState(StatesGroup):
    waiting_channel_username = State()
    waiting_channel_link = State()
    waiting_private_name = State()
    waiting_private_link = State()
    waiting_broadcast = State()

# Класс для управления базой данных
class Database:
    def __init__(self):
        self.db_name = DB_NAME
        
    async def init_db(self):
        """Инициализация базы данных"""
        async with aiosqlite.connect(self.db_name) as db:
            # Таблица пользователей
            await db.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    captcha_passed BOOLEAN DEFAULT 0,
                    subscribed BOOLEAN DEFAULT 0,
                    rules_accepted BOOLEAN DEFAULT 0,
                    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    ai_requests INTEGER DEFAULT 0
                )
            ''')
            
            # Таблица каналов для подписки
            await db.execute('''
                CREATE TABLE IF NOT EXISTS channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel_username TEXT UNIQUE,
                    channel_title TEXT,
                    channel_link TEXT,
                    added_by INTEGER,
                    added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Таблица приватных каналов
            await db.execute('''
                CREATE TABLE IF NOT EXISTS private_channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    link TEXT UNIQUE,
                    added_by INTEGER,
                    added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Таблица администраторов
            await db.execute('''
                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    permissions TEXT DEFAULT 'all',
                    added_by INTEGER,
                    added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Таблица статистики
            await db.execute('''
                CREATE TABLE IF NOT EXISTS stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    metric TEXT,
                    value INTEGER,
                    updated_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            await db.commit()
            
            # Добавляем владельца как админа
            await self.add_admin(OWNER_ID, OWNER_USERNAME.split('@')[-1] if '@' in OWNER_USERNAME else OWNER_USERNAME, OWNER_ID)
            
            # Добавляем приватные каналы по умолчанию
            default_privates = [
                ("💎 Приват #1", "https://t.me/+ZuUNjg1bJ3xiOTIy"),
                ("🔥 Приват #2", "https://t.me/+ud0gESAJTRpiNGY6"),
                ("🌟 Приват #3", "https://t.me/+ImsOnVdV-wkzMzgy"),
                ("🚀 Приват #4", "https://t.me/+GoHxJYZjVHM2OTU8"),
                ("💫 Приват #5", "https://t.me/+OwCjJcf8MLMzMDY0"),
                ("🎯 Приват #6", "https://t.me/+7R5UlNBtS_ozMjI0"),
                ("⚡ Приват #7", "https://t.me/+EXlBIikoHqY5NjM0"),
                ("🎁 Приват #8", "https://t.me/+tB3ELsrzjXYxNTA8"),
                ("💝 Приват #9", "https://t.me/+XS93nu2kjkgwYzEy"),
                ("🎪 Приват #10", "https://t.me/+jtrr7X3DGJAyMzUy"),
            ]
            
            for name, link in default_privates:
                try:
                    await self.add_private_channel(name, link, OWNER_ID)
                except:
                    pass
    
    async def add_user(self, user_id: int, username: str, full_name: str):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                """INSERT OR IGNORE INTO users 
                (user_id, username, full_name) 
                VALUES (?, ?, ?)""",
                (user_id, username, full_name)
            )
            await db.commit()
    
    async def update_user_captcha(self, user_id: int, passed: bool = True):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                "UPDATE users SET captcha_passed = ? WHERE user_id = ?",
                (passed, user_id)
            )
            await db.commit()
    
    async def update_user_subscription(self, user_id: int, subscribed: bool = True):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                "UPDATE users SET subscribed = ? WHERE user_id = ?",
                (subscribed, user_id)
            )
            await db.commit()
    
    async def update_user_rules(self, user_id: int, accepted: bool = True):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                "UPDATE users SET rules_accepted = ? WHERE user_id = ?",
                (accepted, user_id)
            )
            await db.commit()
    
    async def increment_ai_requests(self, user_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                "UPDATE users SET ai_requests = ai_requests + 1 WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()
    
    async def get_user(self, user_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
                return await cursor.fetchone()
    
    async def get_all_users(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT COUNT(*) FROM users") as cursor:
                result = await cursor.fetchone()
                return result[0] if result else 0
    
    async def get_active_users_count(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT COUNT(*) FROM users WHERE last_active > datetime('now', '-7 days')") as cursor:
                result = await cursor.fetchone()
                return result[0] if result else 0
    
    async def get_user_ids(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT user_id FROM users") as cursor:
                rows = await cursor.fetchall()
                return [row[0] for row in rows]
    
    async def add_channel(self, channel_username: str, channel_title: str, channel_link: str, added_by: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                """INSERT OR REPLACE INTO channels 
                (channel_username, channel_title, channel_link, added_by) 
                VALUES (?, ?, ?, ?)""",
                (channel_username, channel_title, channel_link, added_by)
            )
            await db.commit()
    
    async def get_channels(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT * FROM channels ORDER BY id") as cursor:
                return await cursor.fetchall()
    
    async def delete_channel(self, channel_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
            await db.commit()
    
    async def add_private_channel(self, name: str, link: str, added_by: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                """INSERT OR IGNORE INTO private_channels 
                (name, link, added_by) 
                VALUES (?, ?, ?)""",
                (name, link, added_by)
            )
            await db.commit()
    
    async def get_private_channels(self, limit: int = 100):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT * FROM private_channels ORDER BY id LIMIT ?", (limit,)) as cursor:
                return await cursor.fetchall()
    
    async def delete_private_channel(self, channel_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute("DELETE FROM private_channels WHERE id = ?", (channel_id,))
            await db.commit()
    
    async def add_admin(self, user_id: int, username: str, added_by: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                """INSERT OR IGNORE INTO admins 
                (user_id, username, added_by) 
                VALUES (?, ?, ?)""",
                (user_id, username, added_by)
            )
            await db.commit()
    
    async def get_admins(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT * FROM admins") as cursor:
                return await cursor.fetchall()
    
    async def is_admin(self, user_id: int):
        if user_id in ADMIN_IDS:
            return True
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)) as cursor:
                return await cursor.fetchone() is not None
    
    async def remove_admin(self, user_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute("DELETE FROM admins WHERE user_id = ? AND user_id != ?", (user_id, OWNER_ID))
            await db.commit()
    
    async def update_stat(self, metric: str, value: int = 1):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT 1 FROM stats WHERE metric = ?", (metric,)) as cursor:
                exists = await cursor.fetchone()
            
            if exists:
                await db.execute(
                    "UPDATE stats SET value = value + ?, updated_date = CURRENT_TIMESTAMP WHERE metric = ?",
                    (value, metric)
                )
            else:
                await db.execute(
                    "INSERT INTO stats (metric, value) VALUES (?, ?)",
                    (metric, value)
                )
            await db.commit()
    
    async def get_stat(self, metric: str):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("SELECT value FROM stats WHERE metric = ?", (metric,)) as cursor:
                result = await cursor.fetchone()
                return result[0] if result and result[0] else 0
    
    async def get_daily_stats(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute("""
                SELECT DATE(registration_date) as date, COUNT(*) as count 
                FROM users 
                WHERE registration_date > datetime('now', '-30 days')
                GROUP BY DATE(registration_date)
                ORDER BY date DESC
                LIMIT 7
            """) as cursor:
                return await cursor.fetchall()

# Инициализация базы данных
db = Database()

# Вспомогательные функции
async def check_subscription(user_id: int, channel_username: str) -> bool:
    """Проверяет, подписан ли пользователь на канал"""
    try:
        member = await bot.get_chat_member(chat_id=channel_username, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception as e:
        logger.error(f"Ошибка проверки подписки на {channel_username}: {e}")
        return False

def generate_captcha() -> tuple:
    """Генерирует случайную капчу"""
    captcha_types = ['math', 'emoji', 'reverse']
    captcha_type = random.choice(captcha_types)
    
    if captcha_type == 'math':
        operations = ['+', '-', '*']
        num1 = random.randint(1, 15)
        num2 = random.randint(1, 15)
        operation = random.choice(operations)
        
        if operation == '+':
            answer = num1 + num2
        elif operation == '-':
            answer = num1 - num2
        else:
            answer = num1 * num2
        
        question = f"{num1} {operation} {num2} = ?"
        return question, str(answer), "math"
    
    elif captcha_type == 'emoji':
        emojis = ["😀", "😂", "🤔", "🎉", "💯", "🔥", "⭐", "🎁", "💎", "🚀"]
        correct_emoji = random.choice(emojis)
        other_emojis = random.sample([e for e in emojis if e != correct_emoji], 3)
        options = [correct_emoji] + other_emojis
        random.shuffle(options)
        
        question = f"Выберите эмодзи: {', '.join(options)}"
        return question, correct_emoji, "emoji"
    
    else:  # reverse
        words = ["бот", "телеграм", "привет", "мир", "код", "питон", "нейросеть"]
        word = random.choice(words)
        reversed_word = word[::-1]
        question = f"Напишите слово '{word}' задом наперед:"
        return question, reversed_word, "reverse"

async def ai_chatgpt_response(question: str) -> str:
    """Получает ответ от нейросети (упрощенная версия)"""
    try:
        # Простая имитация AI
        responses = [
            "🤖 *AI:* Интересный вопрос! Могу сказать, что это зависит от контекста.",
            "🧠 *AI:* На основе моих знаний, можно сделать следующий вывод...",
            "💡 *AI:* Хороший вопрос! Вот что я думаю об этом:",
            "🌟 *AI:* Давайте разберем этот вопрос подробнее. Вот мой ответ:",
            "⚡ *AI:* Я проанализировал ваш вопрос и вот что могу сказать:"
        ]
        
        # Простая логика ответов на популярные вопросы
        question_lower = question.lower()
        
        if any(word in question_lower for word in ['привет', 'здравствуй', 'hello', 'hi']):
            return random.choice([
                "🤖 *AI:* Привет! Как я могу помочь вам сегодня?",
                "🤖 *AI:* Здравствуйте! Рад вас видеть. Чем могу быть полезен?",
                "🤖 *AI:* Приветствую! Задавайте ваш вопрос."
            ])
        
        elif any(word in question_lower for word in ['как дела', 'как ты', 'настроение']):
            return random.choice([
                "🤖 *AI:* У меня все отлично! Я всегда готов помочь. А у вас как дела?",
                "🤖 *AI:* Спасибо, что спросили! Я функционирую в штатном режиме. Готов отвечать на вопросы!",
                "🤖 *AI:* Все прекрасно! Я здесь, чтобы помогать вам. Чем могу быть полезен?"
            ])
        
        elif any(word in question_lower for word in ['погода', 'температура', 'дождь']):
            return "🌤 *AI:* К сожалению, я не имею доступа к актуальным данным о погоде. Рекомендую воспользоваться специализированными сервисами погоды или метеорологическими приложениями."
        
        elif any(word in question_lower for word in ['время', 'дата', 'который час']):
            current_time = datetime.now().strftime("%H:%M:%S")
            current_date = datetime.now().strftime("%d.%m.%Y")
            return f"⏰ *AI:* Сейчас {current_time}, {current_date}"
        
        elif any(word in question_lower for word in ['бот', 'телеграм', 'тг']):
            return "🤖 *AI:* Я - AI ассистент в Telegram боте. Могу отвечать на вопросы, помогать с информацией и поддерживать беседу. Мои возможности ограничены, но я стараюсь быть полезным!"
        
        elif any(word in question_lower for word in ['создатель', 'разработчик', 'автор']):
            return f"👑 *AI:* Бот создан {OWNER_USERNAME}. По всем вопросам обращайтесь к нему!"
        
        else:
            base_response = random.choice(responses)
            # Добавляем персонализированный ответ
            keywords = ['можно', 'как', 'что', 'почему', 'где', 'когда']
            for keyword in keywords:
                if keyword in question_lower:
                    return f"{base_response}\n\nПо теме '{keyword}' у меня есть информация, которая может быть вам полезна."
            
            return f"{base_response}\n\nВаш вопрос был: '{question[:50]}...'"

    except Exception as e:
        logger.error(f"Ошибка AI: {e}")
        return "🤖 *AI:* Извините, произошла техническая ошибка. Попробуйте задать вопрос еще раз."

def create_main_menu() -> ReplyKeyboardMarkup:
    """Создает главное меню"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎮 Мини-игры"), KeyboardButton(text="🔗 Приватки")],
            [KeyboardButton(text="🤖 Нейросеть"), KeyboardButton(text="📊 Статистика")],
            [KeyboardButton(text="📜 Правила"), KeyboardButton(text="❓ Помощь")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие..."
    )
    return keyboard

def create_admin_keyboard() -> InlineKeyboardMarkup:
    """Создает клавиатуру админ-панели"""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📊 Подробная статистика", callback_data="admin_stats_detailed")],
            [InlineKeyboardButton(text="📈 Графики", callback_data="admin_graphs")],
            [InlineKeyboardButton(text="➕ Добавить канал", callback_data="admin_add_channel")],
            [InlineKeyboardButton(text="🗑 Удалить канал", callback_data="admin_remove_channel")],
            [InlineKeyboardButton(text="➕ Добавить приват", callback_data="admin_add_private")],
            [InlineKeyboardButton(text="🗑 Удалить приват", callback_data="admin_remove_private")],
            [InlineKeyboardButton(text="👥 Управление админами", callback_data="admin_manage_admins")],
            [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast")],
            [InlineKeyboardButton(text="⚙ Настройки", callback_data="admin_settings")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")]
        ]
    )
    return keyboard

def create_games_keyboard() -> InlineKeyboardMarkup:
    """Создает клавиатуру мини-игр"""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎲 Бросить кубик", callback_data="game_dice")],
            [InlineKeyboardButton(text="🎯 Бросить дротик", callback_data="game_dart")],
            [InlineKeyboardButton(text="🏀 Баскетбол", callback_data="game_basketball")],
            [InlineKeyboardButton(text="⚽ Футбол", callback_data="game_football")],
            [InlineKeyboardButton(text="🎰 Слот-машина", callback_data="game_slot")],
            [InlineKeyboardButton(text="🎳 Боулинг", callback_data="game_bowling")],
            [InlineKeyboardButton(text="🎮 Угадай число", callback_data="game_guess")],
            [InlineKeyboardButton(text="🎴 Карточная игра", callback_data="game_cards")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="game_back")]
        ]
    )
    return keyboard

def create_ai_keyboard() -> InlineKeyboardMarkup:
    """Создает клавиатуру для нейросети"""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Задать вопрос", callback_data="ai_question")],
            [InlineKeyboardButton(text="❓ Примеры вопросов", callback_data="ai_examples")],
            [InlineKeyboardButton(text="📊 Моя статистика AI", callback_data="ai_stats")],
            [InlineKeyboardButton(text="ℹ О нейросети", callback_data="ai_info")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="ai_back")]
        ]
    )
    return keyboard

# Обработчики команд
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
    user_id = message.from_user.id
    username = message.from_user.username or ""
    full_name = message.from_user.full_name
    
    await db.add_user(user_id, username, full_name)
    await db.update_stat("starts")
    
    # Отправляем приветственное сообщение с красивым оформлением
    welcome_text = f"""
✨ *Добро пожаловать, {full_name}!* ✨

🤖 *Я - многофункциональный Telegram бот* с уникальными возможностями:

🎮 *Мини-игры* - развлечения на любой вкус
🔗 *Приватные каналы* - эксклюзивный контент
🤖 *Нейросеть* - AI ассистент для общения
📊 *Статистика* - ваша активность в боте
📜 *Правила* - как пользоваться ботом
❓ *Помощь* - поддержка и вопросы

Для начала работы пройдите быструю регистрацию!
👇 *Нажмите на кнопки ниже для навигации*
    """
    
    await message.answer(welcome_text, parse_mode="Markdown", reply_markup=create_main_menu())
    
    # Проверяем, прошел ли пользователь все этапы
    user_data = await db.get_user(user_id)
    
    if not user_data or not user_data[3]:  # Не прошел капчу
        await show_captcha(message, state)
    elif not user_data[4]:  # Не подписался
        await check_all_subscriptions(message, state)
    elif not user_data[5]:  # Не принял правила
        await show_rules(message, state)
    else:
        await message.answer("✅ *Вы уже зарегистрированы! Используйте меню ниже.*", parse_mode="Markdown")

async def show_captcha(message: types.Message, state: FSMContext):
    """Показывает капчу"""
    question, answer, captcha_type = generate_captcha()
    
    await state.set_state(UserState.waiting_captcha)
    await state.update_data(captcha_answer=answer, captcha_type=captcha_type)
    
    if captcha_type == "math":
        captcha_text = f"""
🔐 *Проверка безопасности - Математика*

Решите пример для подтверждения:

`{question}`

*Введите ответ цифрами:*
        """
    elif captcha_type == "emoji":
        captcha_text = f"""
🔐 *Проверка безопасности - Эмодзи*

{question}

*Введите правильное эмодзи:*
        """
    else:  # reverse
        captcha_text = f"""
🔐 *Проверка безопасности - Реверс*

{question}

*Введите ответ:*
        """
    
    await message.answer(captcha_text, parse_mode="Markdown")

@dp.message(UserState.waiting_captcha)
async def process_captcha(message: types.Message, state: FSMContext):
    """Обрабатывает ответ на капчу"""
    user_answer = message.text.strip()
    data = await state.get_data()
    correct_answer = data.get("captcha_answer")
    captcha_type = data.get("captcha_type")
    
    if captcha_type == "emoji":
        # Для эмодзи сравниваем напрямую
        is_correct = user_answer == correct_answer
    else:
        is_correct = user_answer.lower() == correct_answer.lower()
    
    if is_correct:
        await db.update_user_captcha(message.from_user.id)
        await db.update_stat("captcha_passed")
        
        success_text = """
✅ *Капча пройдена успешно!*

🎉 Отлично! Теперь следующий шаг - подписка на каналы.
        """
        await message.answer(success_text, parse_mode="Markdown")
        await check_all_subscriptions(message, state)
    else:
        error_text = """
❌ *Неверный ответ!*

Попробуйте еще раз. Это необходимо для защиты от ботов.
        """
        await message.answer(error_text, parse_mode="Markdown")
        await show_captcha(message, state)

async def check_all_subscriptions(message: types.Message, state: FSMContext):
    """Проверяет подписки на все каналы"""
    channels = await db.get_channels()
    
    if not channels:
        # Если нет каналов, сразу переходим к правилам
        await db.update_user_subscription(message.from_user.id)
        await show_rules(message, state)
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[])
    
    subscription_text = "📢 *Подписка на каналы*\n\nДля доступа ко всем функциям бота необходимо подписаться на наши каналы:\n\n"
    
    for i, channel in enumerate(channels, 1):
        channel_username = channel[1]
        channel_title = channel[2] or channel_username
        channel_link = channel[3] or f"https://t.me/{channel_username.lstrip('@')}"
        
        subscription_text += f"🔹 *{i}. {channel_title}*\n"
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"📢 Подписаться {i}", 
                url=channel_link
            )
        ])
    
    subscription_text += "\n*После подписки нажмите кнопку проверки:*"
    
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(text="✅ Проверить подписки", callback_data="check_subscription"),
        InlineKeyboardButton(text="🔄 Обновить список", callback_data="refresh_subscription")
    ])
    
    await state.set_state(UserState.waiting_subscription)
    await message.answer(subscription_text, parse_mode="Markdown", reply_markup=keyboard)

@dp.callback_query(F.data == "check_subscription")
async def verify_subscription(callback: CallbackQuery, state: FSMContext):
    """Проверяет подписки пользователя"""
    user_id = callback.from_user.id
    channels = await db.get_channels()
    
    all_subscribed = True
    not_subscribed_channels = []
    
    for channel in channels:
        channel_username = channel[1]
        if not await check_subscription(user_id, channel_username):
            all_subscribed = False
            not_subscribed_channels.append(channel[2] or channel_username)
    
    if all_subscribed:
        await db.update_user_subscription(user_id)
        await db.update_stat("subscribed")
        
        success_text = """
✅ *Все подписки подтверждены!*

🎊 Отлично! Вы успешно подписались на все каналы.
        
📜 Теперь ознакомьтесь с правилами использования бота:
        """
        await callback.message.edit_text(success_text, parse_mode="Markdown")
        await show_rules(callback.message, state)
    else:
        channels_list = "\n".join([f"• {ch}" for ch in not_subscribed_channels])
        await callback.answer(
            f"❌ Вы не подписались на:\n{channels_list}\n\nПожалуйста, подпишитесь на все каналы и попробуйте снова.",
            show_alert=True
        )
    
    await callback.answer()

@dp.callback_query(F.data == "refresh_subscription")
async def refresh_subscription(callback: CallbackQuery, state: FSMContext):
    """Обновляет список подписок"""
    await check_all_subscriptions(callback.message, state)
    await callback.answer("🔄 Список обновлен!")

async def show_rules(message: types.Message, state: FSMContext):
    """Показывает правила"""
    rules_text = f"""
📜 *Правила использования бота*

1. 🤝 *Уважение и этикет*
   • Уважайте других пользователей и администрацию
   • Не используйте нецензурную лексику
   • Избегайте конфликтов и оскорблений

2. 📢 *Запрещенный контент*
   • Не распространяйте спам и рекламу
   • Запрещены материалы 18+
   • Не делитесь запрещенным контентом

3. 🛡 *Безопасность*
   • Не пытайтесь взломать бота
   • Не используйте бота для мошенничества
   • Сообщайте об ошибках администратору

4. 🤖 *Использование нейросети*
   • AI предназначен для помощи, а не вредоносных целей
   • Не злоупотребляйте запросами к нейросети
   • Используйте AI для обучения и помощи

5. 📞 *Поддержка и контакты*
   • По всем вопросам: {OWNER_USERNAME}
   • Предложения и идеи приветствуются
   • Технические проблемы решаются оперативно

*Нажимая "✅ Принять правила", вы соглашаетесь со всеми пунктами.*
    """
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Принять правила", callback_data="accept_rules")],
            [InlineKeyboardButton(text="📖 Прочитать еще раз", callback_data="read_rules_again")]
        ]
    )
    
    await state.set_state(UserState.reading_rules)
    await message.answer(rules_text, parse_mode="Markdown", reply_markup=keyboard)

@dp.callback_query(F.data == "accept_rules")
async def accept_rules(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает принятие правил"""
    await db.update_user_rules(callback.from_user.id)
    await db.update_stat("rules_accepted")
    
    welcome_text = f"""
🎉 *Поздравляем, {callback.from_user.full_name}!* 🎉

✅ *Регистрация успешно завершена!*

✨ *Теперь вам доступны все функции бота:*

🎮 *Мини-игры* - разнообразные развлечения
🔗 *Приватные каналы* - эксклюзивный контент
🤖 *Нейросеть* - AI ассистент для общения
📊 *Статистика* - отслеживайте активность
📜 *Правила* - всегда можно перечитать
❓ *Помощь* - поддержка 24/7

👇 *Используйте меню ниже для навигации:*
    """
    
    await callback.message.edit_text(welcome_text, parse_mode="Markdown")
    await callback.message.answer("✨ *Главное меню:*", 
                                 parse_mode="Markdown", 
                                 reply_markup=create_main_menu())
    await state.clear()
    await callback.answer("✅ Правила приняты!")

@dp.callback_query(F.data == "read_rules_again")
async def read_rules_again(callback: CallbackQuery, state: FSMContext):
    """Показывает правила еще раз"""
    await show_rules(callback.message, state)
    await callback.answer()

# Основное меню - Мини-игры
@dp.message(F.text == "🎮 Мини-игры")
async def show_games(message: types.Message):
    """Показывает мини-игры"""
    user_data = await db.get_user(message.from_user.id)
    if not user_data or not (user_data[3] and user_data[4] and user_data[5]):
        await message.answer("⚠️ *Сначала пройдите регистрацию через /start*", parse_mode="Markdown")
        return
    
    games_text = """
🎮 *Мини-игры*

Выберите игру из списка ниже и развлекайтесь!

🎲 *Бросить кубик* - случайное число от 1 до 6
🎯 *Бросить дротик* - попадите в цель!
🏀 *Баскетбол* - забросьте мяч в корзину
⚽ *Футбол* - забивайте пенальти
🎰 *Слот-машина* - испытайте удачу!
🎳 *Боулинг* - сбейте все кегли!
🎮 *Угадай число* - игра на угадывание
🎴 *Карточная игра* - случайная карта

👇 *Выберите игру:*
    """
    
    await message.answer(games_text, parse_mode="Markdown", reply_markup=create_games_keyboard())

@dp.callback_query(F.data.startswith("game_"))
async def process_game(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор игры"""
    game_type = callback.data.split("_")[1]
    
    if game_type == "back":
        await callback.message.delete()
        await callback.answer()
        return
    
    elif game_type == "guess":
        # Игра "Угадай число"
        number = random.randint(1, 100)
        await state.set_state(UserState.waiting_captcha)  # Временно используем для игры
        await state.update_data(game_number=number, attempts=0, max_attempts=7)
        
        await callback.message.edit_text(
            "🎮 *Угадай число*\n\nЯ загадал число от 1 до 100.\nУ вас 7 попыток!\n\nВведите число:",
            parse_mode="Markdown"
        )
        await callback.answer()
        return
    
    elif game_type == "cards":
        # Карточная игра
        cards = ["♠️ Туз", "♠️ Король", "♠️ Дама", "♠️ Валет", "♠️ 10",
                "♥️ Туз", "♥️ Король", "♥️ Дама", "♥️ Валет", "♥️ 10",
                "♦️ Туз", "♦️ Король", "♦️ Дама", "♦️ Валет", "♦️ 10",
                "♣️ Туз", "♣️ Король", "♣️ Дама", "♣️ Валет", "♣️ 10"]
        card = random.choice(cards)
        
        await callback.message.answer(f"🎴 *Ваша карта:* {card}", parse_mode="Markdown")
        await callback.answer("🎴 Карта выпала!")
        return
    
    # Отправляем соответствующую игру
    if game_type == "dice":
        await callback.message.answer_dice(emoji="🎲")
    elif game_type == "dart":
        await callback.message.answer_dice(emoji="🎯")
    elif game_type == "basketball":
        await callback.message.answer_dice(emoji="🏀")
    elif game_type == "football":
        await callback.message.answer_dice(emoji="⚽")
    elif game_type == "slot":
        await callback.message.answer_dice(emoji="🎰")
    elif game_type == "bowling":
        await callback.message.answer_dice(emoji="🎳")
    
    await callback.answer("🎮 Игра началась!")

# Обработка игры "Угадай число"
@dp.message(UserState.waiting_captcha)
async def process_guess_number(message: types.Message, state: FSMContext):
    """Обрабатывает игру 'Угадай число'"""
    data = await state.get_data()
    
    if "game_number" not in data:
        await state.clear()
        return
    
    try:
        user_guess = int(message.text)
        target_number = data["game_number"]
        attempts = data["attempts"] + 1
        max_attempts = data["max_attempts"]
        
        if user_guess < target_number:
            response = f"🔺 *Попытка {attempts}/{max_attempts}*\nМое число больше!"
        elif user_guess > target_number:
            response = f"🔻 *Попытка {attempts}/{max_attempts}*\nМое число меньше!"
        else:
            response = f"""
🎉 *Поздравляем!*

✅ Вы угадали число *{target_number}* за {attempts} попыток!

Отличный результат! 🏆
            """
            await state.clear()
            await message.answer(response, parse_mode="Markdown")
            return
        
        if attempts >= max_attempts:
            response = f"""
😔 *Игра окончена!*

Вы использовали все {max_attempts} попыток.
Загаданное число было: *{target_number}*

Попробуйте еще раз! 🔄
            """
            await state.clear()
        else:
            await state.update_data(attempts=attempts)
        
        await message.answer(response, parse_mode="Markdown")
        
    except ValueError:
        await message.answer("❌ Пожалуйста, введите число!")

# Основное меню - Приватные ссылки
@dp.message(F.text == "🔗 Приватки")
async def send_private_links(message: types.Message):
    """Отправляет приватные ссылки"""
    user_data = await db.get_user(message.from_user.id)
    if not user_data or not (user_data[3] and user_data[4] and user_data[5]):
        await message.answer("⚠️ *Сначала пройдите регистрацию через /start*", parse_mode="Markdown")
        return
    
    private_channels = await db.get_private_channels()
    
    if not private_channels:
        await message.answer("❌ *Приватные каналы временно недоступны.*", parse_mode="Markdown")
        return
    
    # Отправляем частями, чтобы избежать ограничения длины
    chunk_size = 5
    chunks = [private_channels[i:i + chunk_size] for i in range(0, len(private_channels), chunk_size)]
    
    for chunk_num, chunk in enumerate(chunks, 1):
        links_text = f"""
🔗 *Приватные каналы* (страница {chunk_num}/{len(chunks)})

💎 *Эксклюзивный контент только для вас:*
        """
        
        for i, channel in enumerate(chunk, 1):
            name = channel[1] or f"Приват #{channel[0]}"
            link = channel[2]
            links_text += f"\n{i}. {name}\n{link}\n"
        
        if chunk_num == len(chunks):
            links_text += f"\n💫 *Спасибо, что с нами!*\n{OWNER_USERNAME}"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[])
        if chunk_num < len(chunks):
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(text="➡️ Следующая страница", callback_data=f"privates_page_{chunk_num + 1}")
            ])
        
        try:
            await message.answer(links_text, parse_mode="Markdown", disable_web_page_preview=True, reply_markup=keyboard)
        except Exception as e:
            logger.error(f"Ошибка отправки приватных ссылок: {e}")
            # Если сообщение слишком длинное
            for channel in chunk:
                name = channel[1] or f"Приват #{channel[0]}"
                link = channel[2]
                single_text = f"🔗 {name}\n{link}"
                await message.answer(single_text, disable_web_page_preview=True)
        
        await asyncio.sleep(0.3)

@dp.callback_query(F.data.startswith("privates_page_"))
async def show_privates_page(callback: CallbackQuery):
    """Показывает следующую страницу приватных каналов"""
    page_num = int(callback.data.split("_")[2])
    private_channels = await db.get_private_channels()
    
    chunk_size = 5
    chunks = [private_channels[i:i + chunk_size] for i in range(0, len(private_channels), chunk_size)]
    
    if page_num > len(chunks):
        await callback.answer("❌ Это последняя страница!", show_alert=True)
        return
    
    chunk = chunks[page_num - 1]
    
    links_text = f"🔗 *Приватные каналы* (страница {page_num}/{len(chunks)})\n\n"
    
    for i, channel in enumerate(chunk, 1):
        name = channel[1] or f"Приват #{channel[0]}"
        link = channel[2]
        links_text += f"{i}. {name}\n{link}\n\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[])
    if page_num > 1:
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text="⬅️ Предыдущая", callback_data=f"privates_page_{page_num - 1}")
        ])
    if page_num < len(chunks):
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text="➡️ Следующая", callback_data=f"privates_page_{page_num + 1}")
        ])
    
    await callback.message.edit_text(links_text, parse_mode="Markdown", disable_web_page_preview=True, reply_markup=keyboard)
    await callback.answer()

# Основное меню - Нейросеть
@dp.message(F.text == "🤖 Нейросеть")
async def show_ai_menu(message: types.Message):
    """Показывает меню нейросети"""
    user_data = await db.get_user(message.from_user.id)
    if not user_data or not (user_data[3] and user_data[4] and user_data[5]):
        await message.answer("⚠️ *Сначала пройдите регистрацию через /start*", parse_mode="Markdown")
        return
    
    ai_text = """
🤖 *AI Ассистент*

Добро пожаловать в раздел нейросети! Я - ваш виртуальный помощник, готовый ответить на различные вопросы.

✨ *Что я могу:*
• Отвечать на вопросы
• Помогать с информацией
• Поддерживать беседу
• Давать советы
• Объяснять сложные темы

👇 *Выберите действие:*
    """
    
    await message.answer(ai_text, parse_mode="Markdown", reply_markup=create_ai_keyboard())

@dp.callback_query(F.data.startswith("ai_"))
async def process_ai_action(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает действия нейросети"""
    action = callback.data.split("_")[1]
    
    if action == "back":
        await callback.message.delete()
        await callback.answer()
        return
    
    elif action == "question":
        await callback.message.answer(
            "💬 *Задайте ваш вопрос:*\n\nЯ постараюсь дать максимально полезный ответ.",
            parse_mode="Markdown"
        )
        await state.set_state(UserState.ai_waiting_question)
        await callback.answer()
    
    elif action == "examples":
        examples_text = """
❓ *Примеры вопросов для нейросети:*

1. *Общие вопросы:*
• Расскажи о себе
• Какая сегодня дата?
• Как дела?
• Что такое искусственный интеллект?

2. *Помощь и советы:*
• Как научиться программировать?
• Что почитать для саморазвития?
• Как улучшить продуктивность?
• Советы по изучению английского

3. *Технические вопросы:*
• Что такое Python?
• Объясни ООП простыми словами
• Как работает блокчейн?
• Что такое нейронные сети?

4. *Творческие вопросы:*
• Придумай интересную идею для проекта
• Напиши короткий рассказ
• Давай пофантазируем о будущем
• Какие технологии будут через 10 лет?

💡 *Задавайте любые вопросы! Я постараюсь помочь.*
        """
        await callback.message.edit_text(examples_text, parse_mode="Markdown")
        await callback.answer()
    
    elif action == "stats":
        user_data = await db.get_user(callback.from_user.id)
        if user_data:
            ai_requests = user_data[8] if len(user_data) > 8 else 0
            stats_text = f"""
📊 *Ваша статистика AI*

🤖 *Запросов к нейросети:* {ai_requests}
📅 *Дата регистрации:* {user_data[6][:10] if user_data[6] else 'Неизвестно'}

🌟 *Продолжайте использовать AI для обучения и помощи!*
            """
        else:
            stats_text = "❌ *Данные не найдены. Пройдите регистрацию через /start*"
        
        await callback.message.edit_text(stats_text, parse_mode="Markdown")
        await callback.answer()
    
    elif action == "info":
        info_text = f"""
ℹ *О нейросети*

🤖 *Версия AI:* 1.0 (упрощенная)
🧠 *Тип:* Правила-основанный AI
⚡ *Скорость ответа:* Мгновенно
📚 *Знания:* Общие темы, программирование, помощь

✨ *Особенности:*
• Быстрые ответы на вопросы
• Поддержка различных тем
• Простота использования
• Бесплатно для всех пользователей

👑 *Разработчик:* {OWNER_USERNAME}

💡 *Это упрощенная версия AI. В будущем планируются улучшения!*
        """
        await callback.message.edit_text(info_text, parse_mode="Markdown")
        await callback.answer()

@dp.message(UserState.ai_waiting_question)
async def process_ai_question(message: types.Message, state: FSMContext):
    """Обрабатывает вопрос к нейросети"""
    question = message.text
    
    if len(question) < 3:
        await message.answer("❌ *Вопрос слишком короткий. Пожалуйста, напишите более развернутый вопрос.*", parse_mode="Markdown")
        return
    
    # Показываем, что бот думает
    thinking_msg = await message.answer("🤖 *Думаю над ответом...*", parse_mode="Markdown")
    
    # Получаем ответ от AI
    ai_response = await ai_chatgpt_response(question)
    
    # Увеличиваем счетчик запросов
    await db.increment_ai_requests(message.from_user.id)
    await db.update_stat("ai_requests")
    
    # Удаляем сообщение "Думаю..."
    await thinking_msg.delete()
    
    # Отправляем ответ
    await message.answer(ai_response, parse_mode="Markdown")
    await state.clear()

# Основное меню - Статистика
@dp.message(F.text == "📊 Статистика")
async def show_user_stats(message: types.Message):
    """Показывает статистику пользователя"""
    user_data = await db.get_user(message.from_user.id)
    if not user_data or not (user_data[3] and user_data[4] and user_data[5]):
        await message.answer("⚠️ *Сначала пройдите регистрацию через /start*", parse_mode="Markdown")
        return
    
    total_users = await db.get_all_users()
    ai_requests = user_data[8] if len(user_data) > 8 else 0
    
    stats_text = f"""
📊 *Ваша статистика*

👤 *Личные данные:*
• ID: `{user_data[0]}`
• Имя: {user_data[2]}
• Username: @{user_data[1] if user_data[1] else 'Не указан'}
• Дата регистрации: {user_data[6][:10] if user_data[6] else 'Неизвестно'}

✅ *Прогресс регистрации:*
• Капча: {'✅ Пройдена' if user_data[3] else '❌ Не пройдена'}
• Подписки: {'✅ Подписан' if user_data[4] else '❌ Не подписан'}
• Правила: {'✅ Приняты' if user_data[5] else '❌ Не приняты'}

🤖 *Активность AI:*
• Запросов к нейросети: {ai_requests}

🌍 *Общая статистика бота:*
• Всего пользователей: {total_users}

✨ *Продолжайте использовать бота для доступа ко всем функциям!*
    """
    
    await message.answer(stats_text, parse_mode="Markdown")

# Правила
@dp.message(F.text == "📜 Правила")
async def show_rules_again(message: types.Message):
    """Показывает правила"""
    rules_text = f"""
📜 *Краткие правила бота*

1. 🤝 Уважайте других
2. 📢 Не спамьте
3. 🔗 Не делитесь запрещенным контентом
4. 🤖 Используйте AI ответственно
5. 📞 При проблемах: {OWNER_USERNAME}

*Полные правила в разделе регистрации.*
    """
    await message.answer(rules_text, parse_mode="Markdown")

# Помощь
@dp.message(F.text == "❓ Помощь")
async def show_help(message: types.Message):
    """Показывает помощь"""
    help_text = f"""
❓ *Помощь и поддержка*

Если у вас возникли проблемы:

🤖 *Основные команды:*
• /start - запуск бота
• /admin - админ-панель (только для админов)
• /help - эта справка

🛠 *Частые проблемы:*
1. *Не работает кнопка?* - Перезапустите бота /start
2. *Не видно меню?* - Напишите любое сообщение
3. *Ошибка регистрации?* - Пройдите все шаги заново
4. *Не приходят приватки?* - Проверьте, прошли ли регистрацию

📞 *Контакты:*
Создатель: {OWNER_USERNAME}
ID: `{OWNER_ID}`

💫 *Небо пухом Лучший* ✨
    """
    await message.answer(help_text, parse_mode="Markdown")

# Админ-панель (основные функции остаются те же)
@dp.message(Command("admin"))
async def show_admin_panel(message: types.Message):
    """Показывает админ-панель"""
    user_id = message.from_user.id
    
    if not await db.is_admin(user_id):
        await message.answer("⛔ *У вас нет доступа к админ-панели!*", parse_mode="Markdown")
        return
    
    admin_text = f"""
👑 *Админ-панель* | {OWNER_USERNAME}

*Доступные действия:*

📊 *Статистика*
• Подробная статистика бота
• Графики активности

⚙ *Управление контентом*
• Добавить/удалить каналы
• Добавить/удалить приватные каналы

👥 *Управление пользователями*
• Управление администраторами
• Рассылка сообщений

⚡ *Настройки бота*

👇 *Выберите действие:*
    """
    
    await message.answer(admin_text, parse_mode="Markdown", reply_markup=create_admin_keyboard())

# Обработчики админ-панели (остаются похожими, но с улучшениями)
@dp.callback_query(F.data == "admin_stats_detailed")
async def show_admin_stats_detailed(callback: CallbackQuery):
    """Показывает детальную статистику"""
    total_users = await db.get_all_users()
    active_users = await db.get_active_users_count()
    captcha_passed = await db.get_stat("captcha_passed")
    subscribed = await db.get_stat("subscribed")
    rules_accepted = await db.get_stat("rules_accepted")
    starts = await db.get_stat("starts")
    ai_requests = await db.get_stat("ai_requests")
    messages = await db.get_stat("messages")
    
    channels = await db.get_channels()
    private_channels = await db.get_private_channels()
    
    # Получаем статистику по дням
    daily_stats = await db.get_daily_stats()
    daily_text = "\n".join([f"• {row[0]}: {row[1]} пользователей" for row in daily_stats]) if daily_stats else "Нет данных"
    
    stats_text = f"""
📊 *Детальная статистика бота*

👥 *Пользователи:*
• Всего пользователей: `{total_users}`
• Активных (7 дней): `{active_users}`
• Прошли капчу: `{captcha_passed}`
• Подписались: `{subscribed}`
• Приняли правила: `{rules_accepted}`

📈 *Активность:*
• Запусков бота: `{starts}`
• Сообщений: `{messages}`
• Запросов к AI: `{ai_requests}`

📢 *Контент:*
• Каналов для подписки: `{len(channels)}`
• Приватных каналов: `{len(private_channels)}`

📅 *Регистрации за 7 дней:*
{daily_text}

⏰ *Обновлено:* {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}
    """
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_stats_detailed")],
            [InlineKeyboardButton(text="📈 Графики", callback_data="admin_graphs")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")]
        ]
    )
    
    await callback.message.edit_text(stats_text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()

# Остальные обработчики админ-панели остаются похожими...

# Главная функция
async def main():
    """Основная функция запуска бота"""
    logger.info("🚀 Запуск бота...")
    logger.info(f"👑 Владелец: {OWNER_USERNAME} (ID: {OWNER_ID})")
    
    # Инициализируем базу данных
    await db.init_db()
    
    # Запускаем бота
    logger.info("✅ Бот запущен и готов к работе!")
    await dp.start_polling(bot)

# Запуск бота
if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен")
    except Exception as e:
        logger.error(f"❌ Критическая ошибка: {e}")