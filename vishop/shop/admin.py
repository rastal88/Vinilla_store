from django.contrib import admin

from .models import Artist, Offer, PriceHistory, Release, Store


@admin.register(Artist)
class ArtistAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "discogs_id")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Release)
class ReleaseAdmin(admin.ModelAdmin):
    list_display = ("title", "artist", "year", "discogs_id", "label", "format")
    list_filter = ("year", "format")
    search_fields = ("title", "artist__name", "label")
    autocomplete_fields = ("artist",)
    list_select_related = ("artist",)


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "country", "is_active", "sync_cursor")
    list_filter = ("country", "is_active")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("sync_cursor",)


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = (
        "release",
        "store",
        "price",
        "currency",
        "condition",
        "in_stock",
        "last_seen_at",
    )
    list_filter = ("store", "currency", "in_stock")
    search_fields = ("release__title", "release__artist__name", "url", "external_id")
    autocomplete_fields = ("release", "store")
    list_select_related = ("release", "store")
    date_hierarchy = "last_seen_at"


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    list_display = ("offer", "price", "currency", "in_stock", "recorded_at")
    list_filter = ("currency", "in_stock")
    search_fields = ("offer__release__title", "offer__release__artist__name")
    list_select_related = ("offer", "offer__release")
    date_hierarchy = "recorded_at"
    readonly_fields = ("offer", "price", "currency", "in_stock", "recorded_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
