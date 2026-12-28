from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from parsers.base import ParsedOffer

from .models import Artist, Offer, PriceHistory, Release

VINYL_MARKERS = ("vinyl", "lp", "винил")


def is_vinyl(format_name: str) -> bool:
    value = (format_name or "").strip().lower()
    return not value or any(marker in value for marker in VINYL_MARKERS)


@transaction.atomic
def update_offer(store, parsed: ParsedOffer) -> Offer | None:
    if not is_vinyl(parsed.format):
        return None

    offer = None
    if parsed.external_id:
        offer = (
            Offer.objects.select_related("release")
            .filter(store=store, external_id=parsed.external_id)
            .first()
        )
    if offer is None:
        offer = (
            Offer.objects.select_related("release")
            .filter(store=store, url=parsed.url)
            .first()
        )

    if offer is not None and offer.release.discogs_id:
        release = offer.release
    else:
        artist = _get_or_create_artist(parsed.artist)
        release = _get_or_create_release(artist, parsed)

    now = timezone.now()

    if offer is None:
        offer = Offer.objects.create(
            store=store,
            release=release,
            url=parsed.url,
            external_id=parsed.external_id,
            price=parsed.price,
            currency=parsed.currency,
            in_stock=parsed.in_stock,
            condition=parsed.condition,
            last_seen_at=now,
        )
        _record_price(offer)
        return offer

    price_changed = (offer.price, offer.currency) != (parsed.price, parsed.currency)

    offer.release = release
    offer.url = parsed.url
    offer.external_id = parsed.external_id
    offer.price = parsed.price
    offer.currency = parsed.currency
    offer.in_stock = parsed.in_stock
    offer.condition = parsed.condition
    offer.last_seen_at = now
    offer.save()

    if price_changed:
        _record_price(offer)

    return offer


def deactivate_missing_offers(store, active_urls: set[str]) -> int:
    if not active_urls:
        return 0
    return (
        Offer.objects.filter(store=store, in_stock=True)
        .exclude(url__in=active_urls)
        .update(in_stock=False)
    )


def _get_or_create_artist(name: str) -> Artist:
    name = (name or "").strip() or "Неизвестный исполнитель"
    base = slugify(name, allow_unicode=True)[:240] or "artist"
    slug = base
    counter = 2

    while True:
        artist = Artist.objects.filter(slug=slug).first()
        if artist is None:
            return Artist.objects.create(name=name, slug=slug)
        if artist.name == name:
            return artist
        slug = f"{base}-{counter}"
        counter += 1


def _get_or_create_release(artist: Artist, parsed: ParsedOffer) -> Release:
    title = (parsed.title or "").strip() or "Без названия"
    release, created = Release.objects.get_or_create(
        artist=artist,
        title=title,
        year=parsed.year,
        defaults={"label": parsed.label, "format": parsed.format},
    )

    if not created:
        changed = False
        if parsed.label and release.label != parsed.label:
            release.label = parsed.label
            changed = True
        if parsed.format and release.format != parsed.format:
            release.format = parsed.format
            changed = True
        if changed:
            release.save()

    return release


def _record_price(offer: Offer) -> PriceHistory:
    return PriceHistory.objects.create(
        offer=offer,
        price=offer.price,
        currency=offer.currency,
        in_stock=offer.in_stock,
    )
