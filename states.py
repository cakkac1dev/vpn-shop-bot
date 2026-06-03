from aiogram.fsm.state import State, StatesGroup


class PromoStates(StatesGroup):
    waiting_code = State()


class SupportStates(StatesGroup):
    waiting_ticket_body = State()
