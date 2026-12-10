from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from marketplace.models import ItemListing

from . import services
from .models import Payment


def _safe_next(request, default='item_list'):
    """Редирект только на свои страницы — защита от open redirect через параметр next."""
    target = request.POST.get('next', '')
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
    ):
        return target
    return default


@login_required
def cart_view(request):
    items = services.get_cart(request.user)
    total = services.cart_total(items)
    balance = request.user.balance
    return render(request, 'payments/cart.html', {
        'items': items,
        'total': total,
        'balance': balance,
        'enough_funds': balance >= total,
        'has_unavailable': any(i.listing.status != 'Active' for i in items),
    })


@login_required
@require_POST
def cart_add(request, item_id):
    listing = get_object_or_404(ItemListing, pk=item_id)
    try:
        services.add_to_cart(request.user, listing)
    except services.CartError as exc:
        messages.error(request, str(exc))
        return redirect(_safe_next(request))
    messages.success(request, _('"%(title)s" was added to your cart.') % {'title': listing.title})
    return redirect(_safe_next(request))


@login_required
@require_POST
def cart_remove(request, item_id):
    if services.remove_from_cart(request.user, item_id):
        messages.success(request, _('Item removed from your cart.'))
    return redirect('cart')


@login_required
@require_POST
def checkout_view(request):
    try:
        payment = services.checkout(request.user)
    except services.CheckoutError as exc:
        messages.error(request, str(exc))
        return redirect('cart')
    messages.success(
        request,
        _('Payment successful! You paid %(total)s KZT. Bank reference: %(ref)s.')
        % {'total': payment.total, 'ref': payment.bank_reference},
    )
    return redirect('payments')


@login_required
def payments_view(request):
    history = (
        Payment.objects.filter(user=request.user)
        .prefetch_related('items')
    )
    return render(request, 'payments/payments.html', {
        'payments': history,
        'balance': request.user.balance,
    })