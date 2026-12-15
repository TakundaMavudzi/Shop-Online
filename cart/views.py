import hashlib
import json
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST

from store.models import Product
from .models import Order
from .billing_info import BillingInfoForm
from payment.forms import ShippingForm
from payment.models import ShippingAddress

from .cart import Cart, CartError
from .process_order import process_order


def _is_ajax(request):
    return request.headers.get('x-requested-with') == 'XMLHttpRequest'


def _quote_signature(quote):
    values = [
        (item['product'].pk, item['quantity'], str(item['price']))
        for item in quote['items']
    ]
    serialized = json.dumps(values, separators=(',', ':'), sort_keys=True)
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()


def cart_summary(request):
    cart = Cart(request)
    items = cart.get_items()
    subtotal = sum((item['regular_subtotal'] for item in items), Decimal('0.00'))
    discount = sum((item['discount'] for item in items), Decimal('0.00'))
    total = subtotal - discount
    return render(request, 'cart_summary.html', {
        'items': items,
        'subtotal': subtotal,
        'discount': discount,
        'total': total,
    })


@require_POST
def cart_add(request):
    if request.POST.get('action') != 'post':
        return JsonResponse({'error': 'Invalid cart action.'}, status=400)

    try:
        product_id = int(request.POST.get('product_id', ''))
        product_quantity = int(request.POST.get('product_quantity', '1'))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Product and quantity must be valid integers.'}, status=400)

    if product_quantity < 1:
        return JsonResponse({'error': 'Quantity must be at least 1.'}, status=400)

    product = get_object_or_404(Product, id=product_id)
    try:
        cart = Cart(request)
        cart.add(product=product, quantity=product_quantity)
    except CartError as error:
        return JsonResponse({'error': str(error)}, status=400)
    return JsonResponse({'qty': len(cart)})


@require_POST
def cart_delete(request):
    try:
        product_id = int(request.POST.get('product_id', ''))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Product ID must be a valid integer.'}, status=400)

    product = get_object_or_404(Product, pk=product_id)
    cart = Cart(request)
    cart.remove(product)
    if not _is_ajax(request):
        messages.success(request, 'Product removed from your cart.')
        return redirect('cart_summary')
    return JsonResponse({'qty': len(cart)})


@require_POST
def cart_update(request):
    try:
        product_id = int(request.POST.get('product_id', ''))
        quantity = int(request.POST.get('quantity', ''))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Product ID and quantity must be valid integers.'}, status=400)

    product = get_object_or_404(Product, pk=product_id)
    cart = Cart(request)
    try:
        cart.set_quantity(product, quantity)
    except CartError as error:
        if not _is_ajax(request):
            messages.error(request, str(error))
            return redirect('cart_summary')
        return JsonResponse({'error': str(error)}, status=400)
    if not _is_ajax(request):
        messages.success(request, 'Cart quantity updated.')
        return redirect('cart_summary')
    return JsonResponse({'qty': len(cart)})


@login_required
def checkout(request):
    cart = Cart(request)
    saved_shipping_address = ShippingAddress.objects.filter(user=request.user).order_by('-pk').first()
    form = ShippingForm(
        request.POST or None,
        instance=saved_shipping_address,
    )
    try:
        quote = cart.quote()
    except CartError as error:
        messages.error(request, str(error))
        return redirect('cart_summary')

    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                quote = cart.quote(lock_products=True)
                signature = _quote_signature(quote)
                if request.session.get('checkout_quote_signature') != signature:
                    request.session['checkout_quote_signature'] = signature
                    request.session.modified = True
                    form.add_error(
                        None,
                        'Prices or availability changed. Review the updated order before continuing to billing.',
                    )
                    return render(request, 'checkout.html', {
                        'form': form,
                        'quote': quote,
                    }, status=409)

                shipping_address = form.save(commit=False)
                shipping_address.user = request.user
                shipping_address.save()
        except CartError as error:
            messages.error(request, str(error))
            return redirect('cart_summary')
        request.session['checkout_shipping_address_id'] = shipping_address.pk
        request.session['checkout_quote_signature'] = signature
        request.session.modified = True
        return redirect('billing_info')

    request.session['checkout_quote_signature'] = _quote_signature(quote)
    request.session.modified = True
    return render(request, 'checkout.html', {'form': form, 'quote': quote})


@login_required
def billing_info(request):
    address_id = request.session.get('checkout_shipping_address_id')
    if not address_id:
        messages.error(request, 'Enter your shipping information before continuing to billing.')
        return redirect('checkout')
    shipping_address = get_object_or_404(
        ShippingAddress,
        pk=address_id,
        user=request.user,
    )
    cart = Cart(request)
    try:
        quote = cart.quote()
    except CartError as error:
        messages.error(request, str(error))
        return redirect('cart_summary')

    form = BillingInfoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                quote = cart.quote(lock_products=True)
                signature = _quote_signature(quote)
                if request.session.get('checkout_quote_signature') != signature:
                    request.session['checkout_quote_signature'] = signature
                    request.session.modified = True
                    form.add_error(
                        None,
                        'Prices or availability changed. Review the updated order before generating it.',
                    )
                    return render(request, 'billing_info.html', {
                        'form': form,
                        'quote': quote,
                        'shipping_address': shipping_address,
                    }, status=409)

                order = process_order(
                    user=request.user,
                    shipping_address=shipping_address,
                    quote=quote,
                )
        except CartError as error:
            messages.error(request, str(error))
            return redirect('cart_summary')

        cart.clear_session()
        request.session.pop('checkout_quote_signature', None)
        request.session.pop('checkout_shipping_address_id', None)
        request.session.modified = True
        return render(request, 'checkout_success.html', {'order': order})

    request.session['checkout_quote_signature'] = _quote_signature(quote)
    request.session.modified = True
    return render(request, 'billing_info.html', {
        'form': form,
        'quote': quote,
        'shipping_address': shipping_address,
    })


@staff_member_required
def shipping_dashboard(request):
    orders = Order.objects.select_related('user').order_by('-created_at')
    return render(request, 'shipping_dashboard.html', {'orders': orders})


@staff_member_required
def shipping_order_detail(request, order_number):
    order = get_object_or_404(
        Order.objects.select_related('user').prefetch_related('items'),
        order_number=order_number,
    )
    return render(request, 'shipping_order_detail.html', {'order': order})


@staff_member_required
@require_POST
def update_shipping_status(request, order_number):
    with transaction.atomic():
        order = get_object_or_404(
            Order.objects.select_for_update(),
            order_number=order_number,
        )
        action = request.POST.get('action')
        try:
            if action == 'ready_to_ship':
                order.mark_ready_to_ship()
                messages.success(request, 'Payment confirmed externally; order is ready to ship.')
            elif action == 'shipped':
                order.mark_shipped()
                messages.success(request, 'Order marked as shipped.')
            else:
                messages.error(request, 'Choose a valid shipping action.')
        except ValueError as error:
            messages.error(request, str(error))
    return redirect('shipping_order_detail', order_number=order_number)
