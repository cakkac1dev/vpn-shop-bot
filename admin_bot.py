"""Точка входа админ-бота из корня проекта."""

import asyncio

from admin_app.main import main

if __name__ == "__main__":
    asyncio.run(main())
