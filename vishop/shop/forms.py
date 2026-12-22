from django import forms

from .search import SORT_CHOICES


class SearchForm(forms.Form):
    q = forms.CharField(label="Артист или альбом", required=False, max_length=200)
    min_price = forms.DecimalField(
        label="Цена от",
        required=False,
        min_value=0,
        max_digits=10,
        decimal_places=2,
    )
    max_price = forms.DecimalField(
        label="Цена до",
        required=False,
        min_value=0,
        max_digits=10,
        decimal_places=2,
    )
    sort = forms.ChoiceField(
        label="Сортировка",
        choices=SORT_CHOICES,
        required=False,
        initial="relevance",
    )

    def clean(self):
        cleaned_data = super().clean()
        min_price = cleaned_data.get("min_price")
        max_price = cleaned_data.get("max_price")
        if min_price is not None and max_price is not None and min_price > max_price:
            self.add_error("max_price", "Цена «до» должна быть больше «от».")
        return cleaned_data
