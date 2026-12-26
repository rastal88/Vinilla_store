from .base import BaseParser
from .ru.plastinki import PlastinkiParser
from .ru.recordsale import RecordsaleParser
from .ru.rpm45 import Rpm45Parser

PARSERS: dict[tuple[str, str], type[BaseParser]] = {
    ("RU", RecordsaleParser.store_slug): RecordsaleParser,
    ("RU", Rpm45Parser.store_slug): Rpm45Parser,
    ("RU", PlastinkiParser.store_slug): PlastinkiParser,
}


def get_parser(country: str, store_slug: str) -> BaseParser:
    key = (country.upper(), store_slug)
    try:
        parser_class = PARSERS[key]
    except KeyError as error:
        raise LookupError(f"Нет парсера для {country}/{store_slug}") from error
    return parser_class()


def available_parsers() -> dict[tuple[str, str], type[BaseParser]]:
    return dict(PARSERS)
