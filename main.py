"""Telegram бот для афиши мероприятий"""

import logging
import sys
import os
import sqlite3
from datetime import datetime
import json
import warnings
from typing import Dict, Any

# Подавляем предупреждения
warnings.filterwarnings("ignore", category=UserWarning)

# Импорты из telegram
try:
    from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
    from telegram.ext import (
        Application,
        CommandHandler,
        CallbackQueryHandler,
        ConversationHandler,
        MessageHandler,
        filters,
        ContextTypes
    )
    from telegram.warnings import PTBUserWarning

    warnings.filterwarnings("ignore", category=PTBUserWarning)
    from telegram.constants import ParseMode
except ImportError as e:
    print(f"❌ Ошибка импорта telegram: {e}")
    print("📦 Установите библиотеку: pip install python-telegram-bot==20.7")
    sys.exit(1)

# Импорты дополнительных библиотек
try:
    import requests
    from dotenv import load_dotenv
except ImportError as e:
    print(f"❌ Ошибка импорта: {e}")
    print("📦 Установите библиотеки: pip install requests python-dotenv")
    sys.exit(1)

# Загрузка переменных окружения
load_dotenv()

# Токен бота
TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
if not TOKEN:
    print("❌ ОШИБКА: Не найден TELEGRAM_BOT_TOKEN в файле .env")
    print("📝 Создайте файл .env и добавьте строку: TELEGRAM_BOT_TOKEN=ваш_токен_бота")
    sys.exit(1)

# API ключ для Kinopoisk
KINOPOISK_API_KEY = os.getenv('KINOPOISK_API_KEY')
if not KINOPOISK_API_KEY:
    print("⚠️ ПРЕДУПРЕЖДЕНИЕ: Не найден KINOPOISK_API_KEY в файле .env")
    print("Бот будет работать в демо-режиме с тестовыми данными")
    KINOPOISK_API_KEY = "DEMO_MODE"

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

print("✅ Импорты успешно загружены")
print(f"🤖 Токен бота: {TOKEN[:10]}...")
print(f"📊 Режим API: {'ДЕМО' if KINOPOISK_API_KEY == 'DEMO_MODE' else 'РЕАЛЬНЫЙ'}")

# Состояния для ConversationHandler
CITY, GENRE = range(2)


# Класс для работы с базой данных пользователей
class UserDatabase:
    def __init__(self):
        try:
            self.conn = sqlite3.connect('users.db', check_same_thread=False)
            self.cursor = self.conn.cursor()
            self.create_tables()
            print("✅ База данных успешно создана/подключена")
        except Exception as e:
            print(f"❌ Ошибка при создании базы данных: {e}")
            sys.exit(1)

    def create_tables(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                city TEXT DEFAULT 'Москва',
                notifications_enabled BOOLEAN DEFAULT 1,
                favorite_genres TEXT DEFAULT '[]'
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                event_id TEXT,
                event_type TEXT,
                event_name TEXT,
                event_date TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        self.conn.commit()

    def add_user(self, user_id, username, first_name, last_name):
        self.cursor.execute('''
            INSERT OR IGNORE INTO users (user_id, username, first_name, last_name)
            VALUES (?, ?, ?, ?)
        ''', (user_id, username, first_name, last_name))
        self.conn.commit()

    def update_user_city(self, user_id, city):
        self.cursor.execute('''
            UPDATE users SET city = ? WHERE user_id = ?
        ''', (city, user_id))
        self.conn.commit()

    def get_user_settings(self, user_id):
        self.cursor.execute('''
            SELECT city, notifications_enabled, favorite_genres 
            FROM users WHERE user_id = ?
        ''', (user_id,))
        result = self.cursor.fetchone()
        if result:
            return {
                'city': result[0],
                'notifications_enabled': bool(result[1]),
                'favorite_genres': json.loads(result[2])
            }
        return {'city': 'Москва', 'notifications_enabled': True, 'favorite_genres': []}

    def add_to_favorites(self, user_id, event_id, event_type, event_name, event_date):
        self.cursor.execute('''
            INSERT INTO favorites (user_id, event_id, event_type, event_name, event_date)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, event_id, event_type, event_name, event_date))
        self.conn.commit()

    def get_favorites(self, user_id):
        self.cursor.execute('''
            SELECT event_id, event_type, event_name, event_date 
            FROM favorites WHERE user_id = ?
        ''', (user_id,))
        return self.cursor.fetchall()


# Класс для работы с API Kinopoisk (с демо-режимом)
class KinopoiskAPI:
    def __init__(self, api_key):
        self.api_key = api_key
        self.demo_mode = (api_key == "DEMO_MODE")
        if self.demo_mode:
            print("⚠️ Бот работает в демо-режиме с тестовыми данными")

    def get_now_playing_movies(self):
        """Получение фильмов в прокате"""
        if self.demo_mode:
            return self.get_demo_movies()

        try:
            # Здесь был бы реальный API запрос
            return self.get_demo_movies()
        except Exception as e:
            logger.error(f"Error fetching movies: {e}")
            return self.get_demo_movies()

    def get_demo_movies(self):
        """Тестовые данные для демо-режима"""
        return [
            {
                'id': 1,
                'title': 'Дюна: Часть вторая',
                'year': 2024,
                'genre': 'фантастика, боевик',
                'rating': 8.5,
                'description': 'Продолжение эпической саги о Поле Атрейдесе'
            },
            {
                'id': 2,
                'title': 'Мастер и Маргарита',
                'year': 2024,
                'genre': 'драма, фэнтези',
                'rating': 8.1,
                'description': 'Экранизация знаменитого романа Михаила Булгакова'
            },
            {
                'id': 3,
                'title': 'Холоп 2',
                'year': 2024,
                'genre': 'комедия',
                'rating': 7.2,
                'description': 'Продолжение популярной комедии'
            }
        ]

    def get_demo_movies_by_genre(self, genre):
        """Тестовые данные по жанру"""
        movies = {
            'comedy': [
                {'title': 'Холоп 2', 'rating': 7.2, 'year': 2024},
                {'title': 'Полицейский с Рублевки', 'rating': 6.8, 'year': 2023}
            ],
            'drama': [
                {'title': 'Мастер и Маргарита', 'rating': 8.1, 'year': 2024},
                {'title': 'Онегин', 'rating': 7.4, 'year': 2024}
            ],
            'action': [
                {'title': 'Дюна: Часть вторая', 'rating': 8.5, 'year': 2024},
                {'title': 'Майор Гром', 'rating': 7.1, 'year': 2023}
            ]
        }
        return movies.get(genre, movies.get('comedy'))


# Инициализация
print("🚀 Запуск бота Афиша мероприятий...")
db = UserDatabase()
api = KinopoiskAPI(KINOPOISK_API_KEY)


# Обработчики команд
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /start и главного меню"""
    # Определяем, откуда пришел запрос (из сообщения или из callback)
    if update.callback_query:
        # Если это callback от кнопки
        query = update.callback_query
        await query.answer()
        user = query.from_user
        message = query.message
        chat_id = message.chat_id
        send_method = message.edit_text  # Будем редактировать существующее сообщение
    else:
        # Если это обычная команда /start
        user = update.effective_user
        message = update.message
        chat_id = message.chat_id
        send_method = message.reply_text  # Будем отправлять новое сообщение

    # Добавляем пользователя в базу данных
    db.add_user(user.id, user.username, user.first_name, user.last_name)

    welcome_message = (
        f"🎭 Добро пожаловать в бот Афиша мероприятий, {user.first_name}!\n\n"
        "Я помогу вам найти интересные мероприятия:\n"
        "🎬 Фильмы в кинотеатрах\n"
        "🎭 Спектакли в театрах\n\n"
        "Доступные команды:\n"
        "/nowplaying - Фильмы в прокате\n"
        "/genres - Поиск по жанрам\n"
        "/settings - Настройки\n"
        "/favorites - Избранное\n"
        "/help - Помощь"
    )

    keyboard = [
        [InlineKeyboardButton("🎬 Фильмы в прокате", callback_data='nowplaying')],
        [InlineKeyboardButton("🎭 Поиск по жанрам", callback_data='genres')],
        [InlineKeyboardButton("⚙️ Настройки", callback_data='settings')],
        [InlineKeyboardButton("⭐ Избранное", callback_data='favorites')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # Отправляем или редактируем сообщение в зависимости от контекста
    if update.callback_query:
        await send_method(welcome_message, reply_markup=reply_markup)
    else:
        await send_method(welcome_message, reply_markup=reply_markup)

    logger.info(f"User {user.id} started the bot")


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает нажатия на инлайн-кнопки"""
    query = update.callback_query
    await query.answer()

    if query.data == 'nowplaying':
        await now_playing(update, context)
    elif query.data == 'genres':
        await genres_menu(update, context)
    elif query.data == 'settings':
        await settings_menu(update, context)
    elif query.data == 'favorites':
        await show_favorites(update, context)
    elif query.data == 'back_to_main' or query.data == 'main_menu':
        # Передаем update как есть, функция start сама разберется
        await start(update, context)
    elif query.data.startswith('fav_'):
        # Добавление в избранное
        parts = query.data.split('_')
        event_type = parts[1]
        event_id = parts[2]

        user_id = query.from_user.id

        # Получаем название из сообщения
        message_text = query.message.text
        # Извлекаем название фильма (первая строка, убираем звездочки)
        title_line = message_text.split('\n')[0].replace('*', '').strip()

        db.add_to_favorites(
            user_id,
            event_id,
            event_type,
            title_line,
            datetime.now().strftime('%Y-%m-%d')
        )

        # Убираем кнопку "Добавить в избранное"
        await query.edit_message_reply_markup(None)
        await query.message.reply_text("⭐ Добавлено в избранное!")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /help"""
    help_text = (
        "📚 *Справка по использованию бота:*\n\n"
        "*Команды:*\n"
        "/start - Запустить бота\n"
        "/nowplaying - Фильмы в прокате\n"
        "/genres - Поиск фильмов по жанрам\n"
        "/settings - Настройки (город, уведомления)\n"
        "/favorites - Избранные мероприятия\n"
        "/help - Показать это сообщение\n\n"
        "*Как пользоваться:*\n"
        "1. Установите город в настройках\n"
        "2. Ищите фильмы по жанрам\n"
        "3. Добавляйте понравившиеся в избранное"
    )
    await update.message.reply_text(help_text, parse_mode=ParseMode.MARKDOWN)


# Метод 1: Поиск фильмов в прокате
async def now_playing(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает фильмы в прокате"""
    try:
        # Определяем, откуда пришел запрос
        if update.callback_query:
            query = update.callback_query
            chat_id = query.message.chat_id
            # Отправляем новое сообщение, не редактируем старое
            await query.answer()
        else:
            chat_id = update.effective_chat.id

        # Отправляем сообщение о загрузке
        loading_msg = await context.bot.send_message(
            chat_id=chat_id,
            text="🔍 Ищу фильмы в прокате..."
        )

        # Получаем фильмы
        movies = api.get_now_playing_movies()

        if not movies:
            await loading_msg.edit_text("😕 Не удалось найти фильмы в прокате. Попробуйте позже.")
            return

        await loading_msg.delete()

        # Отправляем каждый фильм отдельным сообщением
        for movie in movies:
            movie_text = (
                f"🎬 *{movie['title']}*\n"
                f"📅 Год: {movie['year']}\n"
                f"🎭 Жанр: {movie['genre']}\n"
                f"⭐ Рейтинг: {movie['rating']}\n"
                f"📝 {movie['description']}"
            )

            keyboard = [[InlineKeyboardButton(
                "⭐ Добавить в избранное",
                callback_data=f"fav_movie_{movie['id']}"
            )]]
            reply_markup = InlineKeyboardMarkup(keyboard)

            await context.bot.send_message(
                chat_id=chat_id,
                text=movie_text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=reply_markup
            )

    except Exception as e:
        logger.error(f"Error in now_playing: {e}")
        await context.bot.send_message(
            chat_id=chat_id,
            text="❌ Произошла ошибка при поиске фильмов. Попробуйте позже."
        )
# Метод 2: Поиск по жанру
async def genres_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Показывает меню выбора жанра"""
    query = update.callback_query
    if query:
        await query.answer()
        message = query.message
    else:
        message = update.message

    genres = [
        ("🎭 Комедия", "comedy"),
        ("🎭 Драма", "drama"),
        ("🎭 Боевик", "action"),
        ("🎭 Триллер", "thriller"),
        ("🎭 Ужасы", "horror"),
        ("🎭 Мелодрама", "melodrama"),
        ("🎭 Детектив", "detective"),
        ("🎭 Фантастика", "sci-fi")
    ]

    keyboard = []
    for genre_name, genre_id in genres:
        keyboard.append([InlineKeyboardButton(genre_name, callback_data=f"genre_{genre_id}")])

    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_to_main")])
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = "🎭 *Выберите жанр для поиска:*"

    if query:
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)
    else:
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)

    return GENRE


async def genre_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Показывает фильмы выбранного жанра"""
    query = update.callback_query
    await query.answer()

    genre_id = query.data.split('_')[1]

    # Сохраняем жанр в контексте
    context.user_data['selected_genre'] = genre_id

    # Получаем фильмы по жанру
    movies = api.get_demo_movies_by_genre(genre_id)

    if not movies:
        await query.edit_message_text("😕 Фильмы этого жанра не найдены.")
        return ConversationHandler.END

    text = f"🎭 *Фильмы в жанре:*\n\n"
    for movie in movies:
        text += f"• *{movie['title']}* ({movie['year']}) - ⭐ {movie['rating']}\n"

    keyboard = [
        [InlineKeyboardButton("🔙 К жанрам", callback_data="genres")],
        [InlineKeyboardButton("🏠 Главное меню", callback_data="main_menu")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)

    return ConversationHandler.END


# Метод 3: Настройки пользователя
async def settings_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает меню настроек"""
    query = update.callback_query
    if query:
        await query.answer()
        user_id = query.from_user.id
        message = query.message
    else:
        user_id = update.effective_user.id
        message = update.message

    settings = db.get_user_settings(user_id)

    text = (
        "⚙️ *Ваши настройки:*\n\n"
        f"🏙 Город: {settings['city']}\n"
        f"🔔 Уведомления: {'✅ Включены' if settings['notifications_enabled'] else '❌ Отключены'}\n\n"
        "Что хотите изменить?"
    )

    keyboard = [
        [InlineKeyboardButton("🏙 Изменить город", callback_data='set_city')],
        [InlineKeyboardButton("🔔 Переключить уведомления", callback_data='toggle_notifications')],
        [InlineKeyboardButton("🔙 Назад", callback_data='back_to_main')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if query:
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)
    else:
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)


async def set_city_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Начинает процесс установки города"""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "🏙 Введите название вашего города (например: Москва, Санкт-Петербург, Казань):"
    )
    return CITY


async def save_city(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Сохраняет город пользователя"""
    city = update.message.text
    user_id = update.effective_user.id

    db.update_user_city(user_id, city)

    await update.message.reply_text(f"✅ Город сохранен: {city}")

    # Возвращаемся в меню настроек
    settings = db.get_user_settings(user_id)
    text = (
        "⚙️ *Ваши настройки:*\n\n"
        f"🏙 Город: {settings['city']}\n"
        f"🔔 Уведомления: {'✅ Включены' if settings['notifications_enabled'] else '❌ Отключены'}"
    )

    keyboard = [
        [InlineKeyboardButton("🏙 Изменить город", callback_data='set_city')],
        [InlineKeyboardButton("🔔 Переключить уведомления", callback_data='toggle_notifications')],
        [InlineKeyboardButton("🔙 Назад", callback_data='back_to_main')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)

    return ConversationHandler.END


async def toggle_notifications(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Переключает уведомления"""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    settings = db.get_user_settings(user_id)

    # Инвертируем значение
    new_value = not settings['notifications_enabled']

    # Сохраняем в БД
    db.cursor.execute('''
        UPDATE users SET notifications_enabled = ? WHERE user_id = ?
    ''', (new_value, user_id))
    db.conn.commit()

    status = "включены" if new_value else "отключены"
    await query.edit_message_text(f"✅ Уведомления {status}")

    # Показываем обновленные настройки
    settings = db.get_user_settings(user_id)
    text = (
        "⚙️ *Ваши настройки:*\n\n"
        f"🏙 Город: {settings['city']}\n"
        f"🔔 Уведомления: {'✅ Включены' if settings['notifications_enabled'] else '❌ Отключены'}"
    )

    keyboard = [
        [InlineKeyboardButton("🏙 Изменить город", callback_data='set_city')],
        [InlineKeyboardButton("🔔 Переключить уведомления", callback_data='toggle_notifications')],
        [InlineKeyboardButton("🔙 Назад", callback_data='back_to_main')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)


# Избранное
async def show_favorites(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает избранные мероприятия"""
    query = update.callback_query
    if query:
        await query.answer()
        user_id = query.from_user.id
        message = query.message
    else:
        user_id = update.effective_user.id
        message = update.message

    favorites = db.get_favorites(user_id)

    if not favorites:
        text = "📭 У вас пока нет избранных мероприятий."
        keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data="main_menu")]]
    else:
        text = "⭐ *Ваши избранные мероприятия:*\n\n"
        for fav in favorites:
            event_id, event_type, event_name, event_date = fav
            emoji = "🎬" if event_type == 'movie' else "🎭"
            text += f"{emoji} *{event_name}*\n"
            text += f"   📅 Добавлено: {event_date}\n\n"
        keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data="main_menu")]]

    reply_markup = InlineKeyboardMarkup(keyboard)

    if query:
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)
    else:
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=reply_markup)


# Обработчики callback-кнопок
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает нажатия на инлайн-кнопки"""
    query = update.callback_query
    await query.answer()

    if query.data == 'nowplaying':
        await now_playing(update, context)
    elif query.data == 'genres':
        await genres_menu(update, context)
    elif query.data == 'settings':
        await settings_menu(update, context)
    elif query.data == 'favorites':
        await show_favorites(update, context)
    elif query.data == 'back_to_main' or query.data == 'main_menu':
        await start(update, context)
    elif query.data.startswith('fav_'):
        # Добавление в избранное
        parts = query.data.split('_')
        event_type = parts[1]
        event_id = parts[2]

        user_id = query.from_user.id

        # Получаем название из сообщения
        message_text = query.message.text
        title_line = message_text.split('\n')[0].replace('*', '').strip()

        db.add_to_favorites(
            user_id,
            event_id,
            event_type,
            title_line,
            datetime.now().strftime('%Y-%m-%d')
        )

        await query.edit_message_reply_markup(None)
        await query.message.reply_text("⭐ Добавлено в избранное!")


# Отмена
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отмена текущего действия"""
    await update.message.reply_text("❌ Действие отменено.")
    return ConversationHandler.END


# Обработка ошибок
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Глобальный обработчик ошибок"""
    logger.error(msg="Exception while handling an update:", exc_info=context.error)

    try:
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "❌ Произошла внутренняя ошибка. Пожалуйста, попробуйте позже."
            )
    except:
        pass


def main() -> None:
    """Основная функция запуска бота"""
    print("🔄 Создание приложения бота...")

    # Создаем приложение
    application = Application.builder().token(TOKEN).build()

    # ConversationHandler для жанров
    genre_conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler('genres', genres_menu),
            CallbackQueryHandler(genres_menu, pattern='^genres$')
        ],
        states={
            GENRE: [CallbackQueryHandler(genre_selected, pattern='^genre_')]
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        per_user=True,
        per_chat=True,
        per_message=False
    )

    # ConversationHandler для города
    city_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(set_city_start, pattern='^set_city$')],
        states={
            CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_city)]
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        per_user=True,
        per_chat=True,
        per_message=False
    )

    # Регистрируем обработчики
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('help', help_command))
    application.add_handler(CommandHandler('nowplaying', now_playing))
    application.add_handler(CommandHandler('favorites', show_favorites))
    application.add_handler(genre_conv_handler)
    application.add_handler(city_conv_handler)

    # Обработчики callback-запросов
    application.add_handler(CallbackQueryHandler(button_callback,
                                                 pattern='^(nowplaying|genres|settings|favorites|back_to_main|main_menu|fav_.*)$'))
    application.add_handler(CallbackQueryHandler(toggle_notifications, pattern='^toggle_notifications$'))

    # Глобальный обработчик ошибок
    application.add_error_handler(error_handler)

    # Запускаем бота
    print("✅ Бот успешно запущен!")
    print(f"🤖 Имя бота: @{os.getenv('BOT_USERNAME', 'your_bot_username')}")
    print("📱 Найдите бота в Telegram и отправьте команду /start")
    print("🔄 Бот работает... Для остановки нажмите Ctrl+C")

    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 Бот остановлен пользователем")
    except Exception as e:
        print(f"❌ Критическая ошибка: {e}")
        import traceback

        traceback.print_exc()