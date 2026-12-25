from django.contrib import admin

from .models import HunterProfile, Objective, Transaction


@admin.register(HunterProfile)
class HunterProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'level', 'xp', 'rank')


@admin.register(Objective)
class ObjectiveAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'category', 'difficulty', 'xp_reward', 'is_completed')
    list_filter = ('is_completed', 'difficulty', 'category')


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'transaction_type', 'amount', 'category', 'date')
    list_filter = ('transaction_type', 'category')
