from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Токен бота от BotFather (@BotFather в Telegram)
    BOT_TOKEN: str = "YOUR_TELEGRAM_BOT_TOKEN_HERE"
    
    # Бесплатный API ключ от Google Gemini (получить на https://aistudio.google.com/app/apikey)
    GEMINI_API_KEY: str = "YOUR_GEMINI_API_KEY_HERE"
    
    # Провайдер платежей Telegram (например, ЮKassa. Получается через @BotFather)
    # Пока оставим для будущей монетизации, если захотите продавать запросы
    PAYMENT_PROVIDER_TOKEN: str = "YOUR_PAYMENT_PROVIDER_TOKEN_HERE"

    class Config:
        env_file = ".env"

config = Settings()
