from django.contrib import admin

from .models import Cart, CartItem, Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_name',)
    fields = ('product', 'product_name', 'unit_price', 'quantity')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'user', 'status', 'created_at', 'shipped_at', 'total')
    list_filter = ('status', 'created_at', 'shipped_at')
    search_fields = ('order_number', 'user__username', 'user__email')
    readonly_fields = ('order_number', 'created_at', 'shipped_at')
    inlines = (OrderItemInline,)


admin.site.register(Cart)
admin.site.register(CartItem)
admin.site.register(OrderItem)
