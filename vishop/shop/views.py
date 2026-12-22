from django.core.paginator import Paginator
from django.http import HttpResponseNotFound
from django.shortcuts import render

from .forms import SearchForm
from .search import search_releases

menu = ["О сайте", "Каталог", "Обратная связь", "Войти"]


def index(request):
    form = SearchForm(request.GET or None)
    query = ""
    sort = "relevance"
    min_price = None
    max_price = None

    if form.is_valid():
        query = form.cleaned_data.get("q") or ""
        sort = form.cleaned_data.get("sort") or "relevance"
        min_price = form.cleaned_data.get("min_price")
        max_price = form.cleaned_data.get("max_price")
    else:
        query = (request.GET.get("q") or "").strip()

    releases = search_releases(
        query=query,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
    )
    paginator = Paginator(releases, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)

    return render(
        request,
        "shop/search.html",
        {
            "form": form,
            "page_obj": page_obj,
            "query": query,
            "querystring": params.urlencode(),
            "title": "Поиск пластинок",
        },
    )


def pageNotFound(request, exception):
    return HttpResponseNotFound()


def about(request):
    return render(request, "shop/about.html", {"menu": menu, "title": "О сайте"})
