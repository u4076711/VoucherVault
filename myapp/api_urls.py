from django.urls import path

from . import api

urlpatterns = [
    path('me', api.me, name='api_v1_me'),
    path('shops', api.shops, name='api_v1_shops'),
    path('items', api.items, name='api_v1_items'),
    path('items/<uuid:item_id>', api.item_detail, name='api_v1_item_detail'),
    path('items/<uuid:item_id>/spend', api.spend, name='api_v1_spend'),
]
