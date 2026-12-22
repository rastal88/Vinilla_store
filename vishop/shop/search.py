from django.contrib.postgres.search import TrigramSimilarity
from django.db import connection
from django.db.models import Min, Prefetch, Q, Value
from django.db.models.functions import Concat, Lower

from .models import Offer, Release

SORT_CHOICES = [
    ("relevance", "По релевантности"),
    ("price_asc", "Сначала дешёвые"),
    ("price_desc", "Сначала дорогие"),
]


def search_releases(query="", *, country="RU", min_price=None, max_price=None, sort="relevance"):
    query = " ".join((query or "").split())

    offer_filter = Q(
        offers__in_stock=True,
        offers__store__is_active=True,
        offers__store__country=country,
    )
    if min_price is not None:
        offer_filter &= Q(offers__price__gte=min_price)
    if max_price is not None:
        offer_filter &= Q(offers__price__lte=max_price)

    releases = (
        Release.objects.select_related("artist")
        .annotate(min_price=Min("offers__price", filter=offer_filter))
        .filter(min_price__isnull=False)
    )

    if query:
        if connection.vendor == "postgresql":
            search_text = Concat(Lower("artist__name"), Value(" "), Lower("title"))
            releases = releases.annotate(
                similarity=TrigramSimilarity(search_text, query.lower())
            ).filter(
                Q(similarity__gt=0.1)
                | Q(artist__name__icontains=query)
                | Q(title__icontains=query)
            )
        else:
            for term in query.split():
                releases = releases.filter(
                    Q(artist__name__icontains=term) | Q(title__icontains=term)
                )

    if sort == "price_asc":
        releases = releases.order_by("min_price", "artist__name", "title")
    elif sort == "price_desc":
        releases = releases.order_by("-min_price", "artist__name", "title")
    elif query and connection.vendor == "postgresql":
        releases = releases.order_by("-similarity", "artist__name", "title")
    else:
        releases = releases.order_by("artist__name", "title")

    offers = Offer.objects.filter(
        in_stock=True,
        store__is_active=True,
        store__country=country,
    ).select_related("store").order_by("price")
    if min_price is not None:
        offers = offers.filter(price__gte=min_price)
    if max_price is not None:
        offers = offers.filter(price__lte=max_price)

    return releases.prefetch_related(
        Prefetch("offers", queryset=offers, to_attr="active_offers")
    )
