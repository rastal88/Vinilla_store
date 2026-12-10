from django.http import HttpResponseNotFound
from django.shortcuts import render

from .models import Release

menu = ["О сайте", "Каталог", "Обратная связь", "Войти"]


def index(request):
    releases = Release.objects.select_related("artist").order_by("artist__name", "title")[:20]
    return render(
        request,
        "shop/index.html",
        {"releases": releases, "menu": menu, "title": "Главная страница"},
    )


def pageNotFound(request, exception):
    return HttpResponseNotFound()


def about(request):
    return render(request, "shop/about.html", {"menu": menu, "title": "О сайте"})
