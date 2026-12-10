from django.contrib import admin

from .models import BankAccount, CartItem, Payment, PaymentItem


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    """Баланс можно менять вручную — так в демо «пополняют» счёт."""
    list_display = ('id', 'user', 'balance', 'updated_at')
    search_fields = ('user__username',)
    raw_id_fields = ('user',)


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'listing', 'added_at')
    raw_id_fields = ('user', 'listing')


class PaymentItemInline(admin.TabularInline):
    model = PaymentItem
    extra = 0
    can_delete = False
    readonly_fields = ('listing', 'title', 'price')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'total', 'status', 'bank_reference', 'created_at')
    list_filter = ('status',)
    search_fields = ('user__username', 'bank_reference')
    readonly_fields = ('user', 'total', 'status', 'reason', 'bank_reference', 'created_at')
    inlines = [PaymentItemInline]
