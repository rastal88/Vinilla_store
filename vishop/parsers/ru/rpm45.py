from .recordsale import RecordsaleParser


class Rpm45Parser(RecordsaleParser):
    store_slug = "45rpm"
    base_url = "https://45rpm.ru"
