"""Token-protected JSON API used by the VoucherVault browser extension.

All endpoints live under /api/v1/ and authenticate with a personal API token:

    Authorization: Bearer vv_xxxxxxxx

Endpoints only ever return the token owner's items and items shared with them.
"""
import json
import time
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.db import transaction as db_transaction
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import ApiToken, Item, Transaction

SPEND_DESCRIPTION = 'Spent via browser extension'


def api_error(message, status):
    response = JsonResponse({'error': message}, status=status)
    if status == 401:
        response['WWW-Authenticate'] = 'Bearer realm="vouchervault"'
    return response


def get_bearer_token(request):
    header = request.META.get('HTTP_AUTHORIZATION', '')
    scheme, _sep, value = header.partition(' ')
    if scheme.lower() != 'bearer' or not value.strip():
        return None
    return value.strip()


def rate_limit_per_minute():
    return int(getattr(settings, 'API_RATE_LIMIT_PER_MINUTE', 60))


def check_rate_limit(token):
    """Fixed one-minute window per token. Returns seconds to wait, or 0 if allowed.

    Uses Django's default cache. With several server processes, configure a
    shared cache (e.g. Redis) so the limit is counted across all of them.
    """
    limit = rate_limit_per_minute()
    if limit <= 0:
        return 0
    now = time.time()
    window = int(now // 60)
    key = f'vv-api-rate:{token.id}:{window}'
    cache.add(key, 0, timeout=70)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=70)
        count = 1
    if count > limit:
        return max(1, int(60 - (now % 60)))
    return 0


def client_ip(request):
    return request.META.get('REMOTE_ADDR') or None


def api_token_required(view_func):
    """Authenticate the request with a personal API token or return 401/429."""
    @csrf_exempt
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        token = ApiToken.authenticate(get_bearer_token(request))
        if token is None:
            return api_error('Invalid, expired or missing API token.', 401)
        retry_after = check_rate_limit(token)
        if retry_after:
            response = api_error('Too many requests. Try again in a minute.', 429)
            response['Retry-After'] = str(retry_after)
            return response
        token.mark_used(client_ip(request))
        request.api_token = token
        request.api_user = token.user
        return view_func(request, *args, **kwargs)
    return _wrapped


def accessible_item_ids(user):
    """Ids of items the user owns or that were shared with them."""
    return Item.objects.filter(Q(user=user) | Q(shared_with__shared_with_user=user)).values('id')


def accessible_items(user, with_balance=True):
    """Accessible items, optionally annotated with the sum of their transactions.

    The share filter is applied through an id subquery so that joining the
    shares table can never multiply the transaction sum.
    """
    queryset = Item.objects.filter(id__in=accessible_item_ids(user))
    if with_balance:
        queryset = queryset.annotate(
            balance=Coalesce(
                Sum('transactions__value'),
                Value(0),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )
        )
    return queryset


def active_items(user, with_balance=True):
    """Unused, unexpired items: the ones worth showing while shopping."""
    return accessible_items(user, with_balance).filter(is_used=False, expiry_date__gte=timezone.localdate())


def item_balance(item):
    return item.value + (item.balance or Decimal('0'))


def serialize_item(item, user, include_code=False):
    data = {
        'id': str(item.id),
        'name': item.name,
        'type': item.type,
        'issuer': item.issuer,
        'logo_slug': item.logo_slug,
        'website': item.website,
        'value_type': item.value_type,
        'value': str(item.value),
        'balance': str(item_balance(item)),
        'currency': item.currency,
        'expiry_date': item.expiry_date.isoformat(),
        'is_used': item.is_used,
        'is_owner': item.user_id == user.id,
        'shared_with_me': item.user_id != user.id,
    }
    if include_code:
        data.update({
            'redeem_code': item.redeem_code,
            'pin': item.pin,
            'code_type': item.code_type,
            'code_image_base64': item.qr_code_base64,
            'description': item.description,
        })
    return data


def find_item(user, item_id):
    return accessible_items(user).filter(id=item_id).first()


@require_GET
@api_token_required
def me(request):
    user = request.api_user
    return JsonResponse({
        'id': user.id,
        'username': user.username,
        'token_name': request.api_token.name,
        'token_expires_at': request.api_token.expires_at.isoformat() if request.api_token.expires_at else None,
    })


@require_GET
@api_token_required
def shops(request):
    """One row per shop with the number of active items. No codes are returned."""
    rows = (
        active_items(request.api_user, with_balance=False)
        .order_by()
        .values('issuer', 'logo_slug', 'website')
        .annotate(count=Count('id', distinct=True))
        .order_by('issuer')
    )
    return JsonResponse({'shops': [
        {'issuer': r['issuer'], 'logo_slug': r['logo_slug'], 'website': r['website'], 'count': r['count']}
        for r in rows
    ]})


@require_GET
@api_token_required
def items(request):
    """Active items, optionally filtered by shop (issuer name, website or logo domain)."""
    queryset = active_items(request.api_user)
    shop = request.GET.get('shop', '').strip()
    if shop:
        queryset = queryset.filter(
            Q(issuer__iexact=shop)
            | Q(website__iexact=shop) | Q(website__istartswith=shop + '.')
            | Q(logo_slug__iexact=shop) | Q(logo_slug__istartswith=shop + '.')
        )
    queryset = queryset.select_related('user').order_by('expiry_date', 'name')
    return JsonResponse({'items': [serialize_item(i, request.api_user) for i in queryset]})


@require_GET
@api_token_required
def item_detail(request, item_id):
    item = find_item(request.api_user, item_id)
    if item is None:
        return api_error('Item not found.', 404)
    return JsonResponse(serialize_item(item, request.api_user, include_code=True))


def parse_amount(raw):
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
        return None
    return amount


@require_POST
@api_token_required
def spend(request, item_id):
    """Record a spend on an item. Body: {"amount": "5.00", "description": "optional"}."""
    user = request.api_user
    if find_item(user, item_id) is None:
        return api_error('Item not found.', 404)

    try:
        payload = json.loads(request.body or b'{}')
    except (ValueError, UnicodeDecodeError):
        return api_error('Request body must be JSON.', 400)
    if not isinstance(payload, dict):
        return api_error('Request body must be a JSON object.', 400)

    amount = parse_amount(payload.get('amount'))
    if amount is None:
        return api_error('Amount must be a positive number with at most 2 decimals.', 400)
    description = str(payload.get('description') or SPEND_DESCRIPTION).strip()[:255]

    with db_transaction.atomic():
        # Lock the row so two spends at the same time cannot overdraw the balance.
        item = Item.objects.select_for_update().get(id=item_id)
        if item.user_id != user.id:
            return api_error('Only the owner can record spending on this item.', 403)
        if item.value_type != 'money':
            return api_error('Spending can only be recorded on money vouchers.', 400)
        if item.is_used:
            return api_error('This item is already used.', 409)

        spent_so_far = item.transactions.aggregate(total=Sum('value'))['total'] or Decimal('0')
        balance = item.value + spent_so_far
        if amount > balance:
            return JsonResponse({
                'error': 'Amount is larger than the remaining balance.',
                'balance': str(balance),
                'currency': item.currency,
            }, status=409)

        record = Transaction.objects.create(item=item, description=description, value=-amount)
        new_balance = balance - amount
        if new_balance <= 0:
            item.is_used = True
            item.save(update_fields=['is_used'])

    return JsonResponse({
        'transaction_id': str(record.id),
        'amount': str(amount),
        'balance': str(new_balance),
        'currency': item.currency,
        'is_used': item.is_used,
    }, status=201)
