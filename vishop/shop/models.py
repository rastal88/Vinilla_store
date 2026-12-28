from django.db import models
from django.utils import timezone


class Artist(models.Model):
    name = models.CharField("имя", max_length=255, db_index=True)
    slug = models.SlugField("слаг", max_length=255, unique=True)
    discogs_id = models.PositiveIntegerField("ID на Discogs", null=True, blank=True, unique=True)
    created = models.DateTimeField("создан", auto_now_add=True)
    updated = models.DateTimeField("обновлён", auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name = "Артист"
        verbose_name_plural = "Артисты"

    def __str__(self):
        return self.name


class Release(models.Model):
    artist = models.ForeignKey(
        Artist,
        on_delete=models.CASCADE,
        related_name="releases",
        verbose_name="артист",
    )
    title = models.CharField("название", max_length=255, db_index=True)
    year = models.PositiveSmallIntegerField("год", null=True, blank=True)
    label = models.CharField("лейбл", max_length=255, blank=True)
    format = models.CharField("формат", max_length=100, blank=True)
    discogs_id = models.PositiveIntegerField("ID на Discogs", null=True, blank=True, unique=True)
    discogs_checked_at = models.DateTimeField("проверен в Discogs", null=True, blank=True)
    created = models.DateTimeField("создан", auto_now_add=True)
    updated = models.DateTimeField("обновлён", auto_now=True)

    class Meta:
        ordering = ("artist__name", "title")
        verbose_name = "Релиз"
        verbose_name_plural = "Релизы"
        constraints = [
            models.UniqueConstraint(
                fields=("artist", "title", "year"),
                name="unique_release_artist_title_year",
            ),
        ]

    def __str__(self):
        return f"{self.artist.name} — {self.title}"


class Store(models.Model):
    name = models.CharField("название", max_length=255, unique=True)
    slug = models.SlugField(
        "код парсера",
        max_length=100,
        unique=True,
        help_text="Ключ парсера, например vinylru",
    )
    country = models.CharField(
        "страна",
        max_length=2,
        db_index=True,
        help_text="Код страны ISO 3166-1 alpha-2, например RU",
    )
    base_url = models.URLField("сайт", max_length=500)
    is_active = models.BooleanField("включён", default=True)
    sync_cursor = models.PositiveIntegerField("позиция в sitemap", default=0)
    created = models.DateTimeField("создан", auto_now_add=True)
    updated = models.DateTimeField("обновлён", auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name = "Магазин"
        verbose_name_plural = "Магазины"

    def __str__(self):
        return f"{self.name} ({self.country})"


class Offer(models.Model):
    release = models.ForeignKey(
        Release,
        on_delete=models.CASCADE,
        related_name="offers",
        verbose_name="релиз",
    )
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="offers",
        verbose_name="магазин",
    )
    url = models.URLField("ссылка", max_length=500)
    external_id = models.CharField("ID в магазине", max_length=255, blank=True)
    price = models.DecimalField("цена", max_digits=10, decimal_places=2)
    currency = models.CharField("валюта", max_length=3, default="RUB")
    in_stock = models.BooleanField("в наличии", default=True)
    condition = models.CharField("состояние", max_length=100, blank=True)
    last_seen_at = models.DateTimeField("видели", default=timezone.now)
    created = models.DateTimeField("создано", auto_now_add=True)
    updated = models.DateTimeField("обновлено", auto_now=True)

    class Meta:
        ordering = ("price",)
        verbose_name = "Предложение"
        verbose_name_plural = "Предложения"
        constraints = [
            models.UniqueConstraint(
                fields=("store", "url"),
                name="unique_offer_store_url",
            ),
            models.UniqueConstraint(
                fields=("store", "external_id"),
                condition=~models.Q(external_id=""),
                name="unique_offer_store_external_id",
            ),
        ]
        indexes = [
            models.Index(fields=("release", "in_stock", "price")),
            models.Index(fields=("store", "last_seen_at")),
        ]

    def __str__(self):
        return f"{self.release} — {self.price} {self.currency} ({self.store.name})"


class PriceHistory(models.Model):
    offer = models.ForeignKey(
        Offer,
        on_delete=models.CASCADE,
        related_name="price_history",
        verbose_name="предложение",
    )
    price = models.DecimalField("цена", max_digits=10, decimal_places=2)
    currency = models.CharField("валюта", max_length=3, default="RUB")
    in_stock = models.BooleanField("в наличии", default=True)
    recorded_at = models.DateTimeField("записано", auto_now_add=True)

    class Meta:
        ordering = ("-recorded_at",)
        verbose_name = "Запись истории цен"
        verbose_name_plural = "История цен"
        indexes = [
            models.Index(fields=("offer", "-recorded_at")),
        ]

    def __str__(self):
        return f"{self.offer.release} — {self.price} {self.currency} ({self.recorded_at:%d.%m.%Y})"
