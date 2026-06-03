from aiogram.fsm.state import State, StatesGroup


class AdminIssueStates(StatesGroup):
    waiting_payload = State()


class BroadcastStates(StatesGroup):
    waiting_message = State()
    confirm = State()


class SearchStates(StatesGroup):
    waiting_query = State()


class AdminPlanPriceStates(StatesGroup):
    waiting_price_line = State()


class StockUploadStates(StatesGroup):
    waiting_items = State()


class DirectMessageStates(StatesGroup):
    waiting_user = State()
    waiting_text = State()


class ServerPoolStates(StatesGroup):
    waiting_configs = State()
