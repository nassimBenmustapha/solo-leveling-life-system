from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render

from django.utils import timezone

from .forms import (
    DopamineHabitForm,
    LearningLogForm,
    ObjectiveForm,
    PlayerNoteForm,
    RegisterForm,
    SelfVersionForm,
    TrainingSessionForm,
    TransactionForm,
    VaultItemForm,
)
from .models import (
    DopamineHabit,
    HunterProfile,
    LearningLog,
    Objective,
    PlayerNote,
    SelfVersion,
    TrainingSession,
    Transaction,
    VaultItem,
)
from .translations import TRANSLATIONS


def landing_view(request):
    return render(request, 'tracker/landing.html')


def set_language(request, lang_code):
    if lang_code in TRANSLATIONS:
        request.session['lang'] = lang_code
    return redirect(request.META.get('HTTP_REFERER', 'landing'))


def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            HunterProfile.objects.get_or_create(user=user)
            login(request, user)
            messages.success(request, '[ SYSTEM ] Player awakening complete. Welcome, Hunter.')
            return redirect('dashboard')
    else:
        form = RegisterForm()
    return render(request, 'tracker/register.html', {'form': form})


@login_required
def dashboard(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    obj_qs = Objective.objects.filter(user=request.user)
    if profile.categories_list:
        obj_qs = obj_qs.filter(category__in=profile.categories_list)
    active_objectives = obj_qs.filter(is_completed=False)[:6]
    completed_count = obj_qs.filter(is_completed=True).count()
    active_count = obj_qs.filter(is_completed=False).count()

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    balance = income_total - expense_total
    recent_transactions = Transaction.objects.filter(user=request.user)[:6]

    obj_form = ObjectiveForm()
    if profile.categories_list:
        obj_form.fields['category'].choices = [
            (c, l) for c, l in Objective.CATEGORY_CHOICES if c in profile.categories_list
        ]

    context = {
        'profile': profile,
        'active_objectives': active_objectives,
        'active_count': active_count,
        'completed_count': completed_count,
        'income_total': income_total,
        'expense_total': expense_total,
        'balance': balance,
        'recent_transactions': recent_transactions,
        'objective_form': obj_form,
        'transaction_form': TransactionForm(),
    }
    return render(request, 'tracker/dashboard.html', context)


@login_required
def objectives_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    status_filter = request.GET.get('status', 'all')
    objectives = Objective.objects.filter(user=request.user)
    if profile.categories_list:
        objectives = objectives.filter(category__in=profile.categories_list)
    if status_filter == 'active':
        objectives = objectives.filter(is_completed=False)
    elif status_filter == 'completed':
        objectives = objectives.filter(is_completed=True)

    form = ObjectiveForm()
    if profile.categories_list:
        form.fields['category'].choices = [
            (c, l) for c, l in Objective.CATEGORY_CHOICES if c in profile.categories_list
        ]

    return render(
        request,
        'tracker/objectives.html',
        {
            'profile': profile,
            'objectives': objectives,
            'status_filter': status_filter,
            'form': form,
        },
    )


@login_required
def objective_create(request):
    if request.method == 'POST':
        form = ObjectiveForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.user = request.user
            obj.xp_reward = Objective.DIFFICULTY_XP.get(obj.difficulty, 25)
            obj.save()
            messages.success(request, f'[ SYSTEM ] New Quest accepted: "{obj.title}" (+{obj.xp_reward} XP).')
    return redirect(request.POST.get('next', 'objectives_list'))


@login_required
def objective_complete(request, pk):
    obj = get_object_or_404(Objective, pk=pk, user=request.user)
    if request.method == 'POST' and not obj.is_completed:
        leveled_up = obj.complete()
        if leveled_up:
            profile = request.user.hunter_profile
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! You are now Level {profile.level} ({profile.rank}-Rank: {profile.title}).',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Quest "{obj.title}" cleared! +{obj.xp_reward} XP.')
    return redirect(request.POST.get('next', 'objectives_list'))


@login_required
def objective_delete(request, pk):
    obj = get_object_or_404(Objective, pk=pk, user=request.user)
    if request.method == 'POST':
        obj.delete()
        messages.info(request, '[ SYSTEM ] Quest removed from log.')
    return redirect(request.POST.get('next', 'objectives_list'))


@login_required
def finance_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    transactions = Transaction.objects.filter(user=request.user)
    income_total = (
        transactions.filter(transaction_type='INCOME').aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        transactions.filter(transaction_type='EXPENSE').aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    balance = income_total - expense_total

    # Group expenses by category for the diagram
    expense_by_cat = (
        transactions.filter(transaction_type='EXPENSE')
        .values('category')
        .annotate(total=Sum('amount'))
        .order_by('-total')
    )
    cat_labels = [dict(Transaction.CATEGORY_CHOICES).get(row['category'], row['category']) for row in expense_by_cat]
    cat_values = [float(row['total']) for row in expense_by_cat]

    # Daily expense trend by date
    daily_qs = (
        transactions.filter(transaction_type='EXPENSE')
        .values('date')
        .annotate(total=Sum('amount'))
        .order_by('date')
    )
    daily_labels = [row['date'].strftime('%Y-%m-%d') for row in daily_qs]
    daily_expenses = [float(row['total']) for row in daily_qs]
    daily_budget_line = [float(profile.daily_budget) for _ in daily_qs]

    return render(
        request,
        'tracker/finance.html',
        {
            'profile': profile,
            'transactions': transactions,
            'income_total': income_total,
            'expense_total': expense_total,
            'balance': balance,
            'cat_labels': cat_labels,
            'cat_values': cat_values,
            'daily_labels': daily_labels,
            'daily_expenses': daily_expenses,
            'daily_budget_line': daily_budget_line,
            'form': TransactionForm(),
        },
    )


@login_required
def set_budget(request):
    if request.method == 'POST':
        profile, _ = HunterProfile.objects.get_or_create(user=request.user)
        try:
            daily = Decimal(request.POST.get('daily_budget', '0'))
            if daily >= 0:
                profile.daily_budget = daily
                profile.save()
                messages.success(
                    request,
                    f'[ SYSTEM ] Daily budget set to {daily} {profile.currency_symbol} (Monthly: {profile.monthly_budget} {profile.currency_symbol}).',
                )
        except Exception:
            messages.error(request, '[ ERROR ] Invalid budget amount.')
    return redirect('finance_list')


@login_required
def set_currency(request):
    if request.method == 'POST':
        profile, _ = HunterProfile.objects.get_or_create(user=request.user)
        curr = request.POST.get('currency', 'TND')
        if curr in HunterProfile.CURRENCY_SYMBOLS:
            profile.currency = curr
            profile.save()
            messages.success(request, f'[ SYSTEM ] Currency switched to {curr} ({profile.currency_symbol}).')
    return redirect(request.POST.get('next', 'finance_list'))


@login_required
def settings_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        curr = request.POST.get('currency', 'TND')
        if curr in HunterProfile.CURRENCY_SYMBOLS:
            profile.currency = curr

        try:
            daily = Decimal(request.POST.get('daily_budget', '0'))
            if daily >= 0:
                profile.daily_budget = daily
        except Exception:
            pass

        lang = request.POST.get('lang', 'en')
        if lang in TRANSLATIONS:
            request.session['lang'] = lang

        theme = request.POST.get('theme', 'CYAN')
        if theme in HunterProfile.THEME_COLORS:
            profile.theme = theme

        if request.POST.get('clear_background') == 'on':
            profile.background_image = None
        elif 'background_image' in request.FILES:
            profile.background_image = request.FILES['background_image']
        profile.bg_size = request.POST.get('bg_size', 'cover')
        profile.bg_position = request.POST.get('bg_position', 'center')
        profile.bg_style = request.POST.get('bg_style', 'BOTH')

        sports = request.POST.getlist('preferred_sports')
        categories = request.POST.getlist('preferred_categories')
        profile.preferred_sports = ','.join(sports)
        profile.preferred_categories = ','.join(categories)
        profile.enable_quests = request.POST.get('enable_quests') == 'on'
        profile.enable_training = request.POST.get('enable_training') == 'on'
        profile.enable_learning = request.POST.get('enable_learning') == 'on'
        profile.enable_finance = request.POST.get('enable_finance') == 'on'
        profile.enable_dopamine = request.POST.get('enable_dopamine') == 'on'
        profile.enable_vault = request.POST.get('enable_vault') == 'on'
        profile.enable_notes = request.POST.get('enable_notes') == 'on'
        profile.enable_compare = request.POST.get('enable_compare') == 'on'
        profile.save()
        messages.success(request, '[ SYSTEM ] Hunter parameters updated.')
        return redirect('settings_view')

    return render(
        request,
        'tracker/settings.html',
        {
            'profile': profile,
            'sport_choices': TrainingSession.SPORT_CHOICES,
            'category_choices': Objective.CATEGORY_CHOICES,
            'selected_sports': profile.sports_list,
            'selected_categories': profile.categories_list,
        },
    )


@login_required
def transaction_create(request):
    if request.method == 'POST':
        form = TransactionForm(request.POST)
        if form.is_valid():
            tx = form.save(commit=False)
            tx.user = request.user
            tx.save()
            messages.success(request, f'[ SYSTEM ] Treasury updated: {tx.title}.')
    return redirect(request.POST.get('next', 'finance_list'))


@login_required
def settings_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        curr = request.POST.get('currency', 'TND')
        if curr in HunterProfile.CURRENCY_SYMBOLS:
            profile.currency = curr

        try:
            daily = Decimal(request.POST.get('daily_budget', '0'))
            if daily >= 0:
                profile.daily_budget = daily
        except Exception:
            pass

        lang = request.POST.get('lang', 'en')
        if lang in TRANSLATIONS:
            request.session['lang'] = lang

        theme = request.POST.get('theme', 'CYAN')
        if theme in HunterProfile.THEME_COLORS:
            profile.theme = theme

        if request.POST.get('clear_background') == 'on':
            profile.background_image = None
        elif 'background_image' in request.FILES:
            profile.background_image = request.FILES['background_image']
        profile.bg_size = request.POST.get('bg_size', 'cover')
        profile.bg_position = request.POST.get('bg_position', 'center')
        profile.bg_style = request.POST.get('bg_style', 'BOTH')

        sports = request.POST.getlist('preferred_sports')
        categories = request.POST.getlist('preferred_categories')
        profile.preferred_sports = ','.join(sports)
        profile.preferred_categories = ','.join(categories)
        profile.enable_quests = request.POST.get('enable_quests') == 'on'
        profile.enable_training = request.POST.get('enable_training') == 'on'
        profile.enable_learning = request.POST.get('enable_learning') == 'on'
        profile.enable_finance = request.POST.get('enable_finance') == 'on'
        profile.enable_dopamine = request.POST.get('enable_dopamine') == 'on'
        profile.enable_vault = request.POST.get('enable_vault') == 'on'
        profile.enable_notes = request.POST.get('enable_notes') == 'on'
        profile.enable_compare = request.POST.get('enable_compare') == 'on'
        profile.save()
        messages.success(request, '[ SYSTEM ] Hunter parameters updated.')
        return redirect('settings_view')

    return render(
        request,
        'tracker/settings.html',
        {
            'profile': profile,
            'sport_choices': TrainingSession.SPORT_CHOICES,
            'category_choices': Objective.CATEGORY_CHOICES,
            'selected_sports': profile.sports_list,
            'selected_categories': profile.categories_list,
        },
    )


@login_required
def training_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    sessions = TrainingSession.objects.filter(user=request.user)
    if profile.sports_list:
        sessions = sessions.filter(sport__in=profile.sports_list)
    total_sessions = sessions.count()
    sleep_ok_count = sessions.filter(sleep_hours__gte=8).count()
    diet_ok_count = sessions.filter(diet_on_track=True).count()

    last_with_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    last_with_height = TrainingSession.objects.filter(user=request.user, height_cm__isnull=False).first()
    initial_data = {}
    if last_with_weight:
        initial_data['weight_kg'] = last_with_weight.weight_kg
    if last_with_height:
        initial_data['height_cm'] = last_with_height.height_cm

    form = TrainingSessionForm(initial=initial_data)
    if profile.sports_list:
        form.fields['sport'].choices = [
            (s, l) for s, l in TrainingSession.SPORT_CHOICES if s in profile.sports_list
        ]

    return render(
        request,
        'tracker/training.html',
        {
            'profile': profile,
            'sessions': sessions,
            'total_sessions': total_sessions,
            'sleep_ok_count': sleep_ok_count,
            'diet_ok_count': diet_ok_count,
            'form': form,
        },
    )


@login_required
def training_create(request):
    if request.method == 'POST':
        form = TrainingSessionForm(request.POST)
        if form.is_valid():
            session = form.save(commit=False)
            session.user = request.user
            session.xp_reward = session.calculate_xp()
            session.save()
            profile, _ = HunterProfile.objects.get_or_create(user=request.user)
            leveled_up = profile.add_xp(session.xp_reward)
            if leveled_up:
                messages.success(
                    request,
                    f'[ SYSTEM ] LEVEL UP! Training cleared (+{session.xp_reward} XP). Now Level {profile.level}!',
                )
            else:
                messages.success(
                    request,
                    f'[ SYSTEM ] Training logged: {session.get_sport_display()} (+{session.xp_reward} XP).',
                )
    return redirect('training_list')


@login_required
def learning_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    logs = LearningLog.objects.filter(user=request.user)
    return render(
        request,
        'tracker/learning.html',
        {
            'profile': profile,
            'logs': logs,
            'total_logs': logs.count(),
            'form': LearningLogForm(),
        },
    )


@login_required
def learning_create(request):
    if request.method == 'POST':
        form = LearningLogForm(request.POST, request.FILES)
        if form.is_valid():
            log = form.save(commit=False)
            log.user = request.user
            log.xp_reward = 30
            log.save()
            profile, _ = HunterProfile.objects.get_or_create(user=request.user)
            leveled_up = profile.add_xp(log.xp_reward)
            if leveled_up:
                messages.success(
                    request,
                    f'[ SYSTEM ] LEVEL UP! Knowledge absorbed (+{log.xp_reward} XP). Now Level {profile.level}!',
                )
            else:
                messages.success(
                    request,
                    f'[ SYSTEM ] Knowledge logged: "{log.title}" (+{log.xp_reward} XP).',
                )
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def learning_delete(request, pk):
    log = get_object_or_404(LearningLog, pk=pk, user=request.user)
    if request.method == 'POST':
        log.delete()
        messages.info(request, '[ SYSTEM ] Knowledge entry removed.')
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def training_delete(request, pk):
    session = get_object_or_404(TrainingSession, pk=pk, user=request.user)
    if request.method == 'POST':
        session.delete()
        messages.info(request, '[ SYSTEM ] Training log removed.')
    return redirect('training_list')


@login_required
def learning_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    logs = LearningLog.objects.filter(user=request.user)
    return render(
        request,
        'tracker/learning.html',
        {
            'profile': profile,
            'logs': logs,
            'total_logs': logs.count(),
            'form': LearningLogForm(),
        },
    )


@login_required
def learning_create(request):
    if request.method == 'POST':
        form = LearningLogForm(request.POST, request.FILES)
        if form.is_valid():
            log = form.save(commit=False)
            log.user = request.user
            log.xp_reward = 30
            log.save()
            profile, _ = HunterProfile.objects.get_or_create(user=request.user)
            leveled_up = profile.add_xp(log.xp_reward)
            if leveled_up:
                messages.success(
                    request,
                    f'[ SYSTEM ] LEVEL UP! Knowledge absorbed (+{log.xp_reward} XP). Now Level {profile.level}!',
                )
            else:
                messages.success(
                    request,
                    f'[ SYSTEM ] Knowledge logged: "{log.title}" (+{log.xp_reward} XP).',
                )
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def learning_delete(request, pk):
    log = get_object_or_404(LearningLog, pk=pk, user=request.user)
    if request.method == 'POST':
        log.delete()
        messages.info(request, '[ SYSTEM ] Knowledge entry removed.')
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def transaction_delete(request, pk):
    tx = get_object_or_404(Transaction, pk=pk, user=request.user)
    if request.method == 'POST':
        tx.delete()
        messages.info(request, '[ SYSTEM ] Transaction record deleted.')
    return redirect(request.POST.get('next', 'finance_list'))


@login_required
def settings_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        curr = request.POST.get('currency', 'TND')
        if curr in HunterProfile.CURRENCY_SYMBOLS:
            profile.currency = curr

        try:
            daily = Decimal(request.POST.get('daily_budget', '0'))
            if daily >= 0:
                profile.daily_budget = daily
        except Exception:
            pass

        lang = request.POST.get('lang', 'en')
        if lang in TRANSLATIONS:
            request.session['lang'] = lang

        theme = request.POST.get('theme', 'CYAN')
        if theme in HunterProfile.THEME_COLORS:
            profile.theme = theme

        if request.POST.get('clear_background') == 'on':
            profile.background_image = None
        elif 'background_image' in request.FILES:
            profile.background_image = request.FILES['background_image']
        profile.bg_size = request.POST.get('bg_size', 'cover')
        profile.bg_position = request.POST.get('bg_position', 'center')
        profile.bg_style = request.POST.get('bg_style', 'BOTH')

        sports = request.POST.getlist('preferred_sports')
        categories = request.POST.getlist('preferred_categories')
        profile.preferred_sports = ','.join(sports)
        profile.preferred_categories = ','.join(categories)
        profile.enable_quests = request.POST.get('enable_quests') == 'on'
        profile.enable_training = request.POST.get('enable_training') == 'on'
        profile.enable_learning = request.POST.get('enable_learning') == 'on'
        profile.enable_finance = request.POST.get('enable_finance') == 'on'
        profile.enable_dopamine = request.POST.get('enable_dopamine') == 'on'
        profile.enable_vault = request.POST.get('enable_vault') == 'on'
        profile.enable_notes = request.POST.get('enable_notes') == 'on'
        profile.enable_compare = request.POST.get('enable_compare') == 'on'
        profile.save()
        messages.success(request, '[ SYSTEM ] Hunter parameters updated.')
        return redirect('settings_view')

    return render(
        request,
        'tracker/settings.html',
        {
            'profile': profile,
            'sport_choices': TrainingSession.SPORT_CHOICES,
            'category_choices': Objective.CATEGORY_CHOICES,
            'selected_sports': profile.sports_list,
            'selected_categories': profile.categories_list,
        },
    )


@login_required
def training_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    sessions = TrainingSession.objects.filter(user=request.user)
    if profile.sports_list:
        sessions = sessions.filter(sport__in=profile.sports_list)
    total_sessions = sessions.count()
    sleep_ok_count = sessions.filter(sleep_hours__gte=8).count()
    diet_ok_count = sessions.filter(diet_on_track=True).count()

    last_with_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    last_with_height = TrainingSession.objects.filter(user=request.user, height_cm__isnull=False).first()
    initial_data = {}
    if last_with_weight:
        initial_data['weight_kg'] = last_with_weight.weight_kg
    if last_with_height:
        initial_data['height_cm'] = last_with_height.height_cm

    form = TrainingSessionForm(initial=initial_data)
    if profile.sports_list:
        form.fields['sport'].choices = [
            (s, l) for s, l in TrainingSession.SPORT_CHOICES if s in profile.sports_list
        ]

    return render(
        request,
        'tracker/training.html',
        {
            'profile': profile,
            'sessions': sessions,
            'total_sessions': total_sessions,
            'sleep_ok_count': sleep_ok_count,
            'diet_ok_count': diet_ok_count,
            'form': form,
        },
    )


@login_required
def training_create(request):
    if request.method == 'POST':
        form = TrainingSessionForm(request.POST)
        if form.is_valid():
            session = form.save(commit=False)
            session.user = request.user
            session.xp_reward = session.calculate_xp()
            session.save()
            profile, _ = HunterProfile.objects.get_or_create(user=request.user)
            leveled_up = profile.add_xp(session.xp_reward)
            if leveled_up:
                messages.success(
                    request,
                    f'[ SYSTEM ] LEVEL UP! Training cleared (+{session.xp_reward} XP). Now Level {profile.level}!',
                )
            else:
                messages.success(
                    request,
                    f'[ SYSTEM ] Training logged: {session.get_sport_display()} (+{session.xp_reward} XP).',
                )
    return redirect('training_list')


@login_required
def learning_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    logs = LearningLog.objects.filter(user=request.user)
    return render(
        request,
        'tracker/learning.html',
        {
            'profile': profile,
            'logs': logs,
            'total_logs': logs.count(),
            'form': LearningLogForm(),
        },
    )


@login_required
def learning_create(request):
    if request.method == 'POST':
        form = LearningLogForm(request.POST, request.FILES)
        if form.is_valid():
            log = form.save(commit=False)
            log.user = request.user
            log.xp_reward = 30
            log.save()
            profile, _ = HunterProfile.objects.get_or_create(user=request.user)
            leveled_up = profile.add_xp(log.xp_reward)
            if leveled_up:
                messages.success(
                    request,
                    f'[ SYSTEM ] LEVEL UP! Knowledge absorbed (+{log.xp_reward} XP). Now Level {profile.level}!',
                )
            else:
                messages.success(
                    request,
                    f'[ SYSTEM ] Knowledge logged: "{log.title}" (+{log.xp_reward} XP).',
                )
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def learning_delete(request, pk):
    log = get_object_or_404(LearningLog, pk=pk, user=request.user)
    if request.method == 'POST':
        log.delete()
        messages.info(request, '[ SYSTEM ] Knowledge entry removed.')
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def training_delete(request, pk):
    session = get_object_or_404(TrainingSession, pk=pk, user=request.user)
    if request.method == 'POST':
        session.delete()
        messages.info(request, '[ SYSTEM ] Training log removed.')
    return redirect('training_list')


@login_required
def learning_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    logs = LearningLog.objects.filter(user=request.user)
    return render(
        request,
        'tracker/learning.html',
        {
            'profile': profile,
            'logs': logs,
            'total_logs': logs.count(),
            'form': LearningLogForm(),
        },
    )


@login_required
def learning_create(request):
    if request.method == 'POST':
        form = LearningLogForm(request.POST, request.FILES)
        if form.is_valid():
            log = form.save(commit=False)
            log.user = request.user
            log.xp_reward = 30
            log.save()
            profile, _ = HunterProfile.objects.get_or_create(user=request.user)
            leveled_up = profile.add_xp(log.xp_reward)
            if leveled_up:
                messages.success(
                    request,
                    f'[ SYSTEM ] LEVEL UP! Knowledge absorbed (+{log.xp_reward} XP). Now Level {profile.level}!',
                )
            else:
                messages.success(
                    request,
                    f'[ SYSTEM ] Knowledge logged: "{log.title}" (+{log.xp_reward} XP).',
                )
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def learning_delete(request, pk):
    log = get_object_or_404(LearningLog, pk=pk, user=request.user)
    if request.method == 'POST':
        log.delete()
        messages.info(request, '[ SYSTEM ] Knowledge entry removed.')
    return redirect('learning_list')


@login_required
def dopamine_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    habits = DopamineHabit.objects.filter(user=request.user)
    total_xp_gained = 0
    leveled_up_any = False
    for h in habits:
        xp_gained, leveled = h.claim_daily_xp()
        total_xp_gained += xp_gained
        leveled_up_any = leveled_up_any or leveled
    if total_xp_gained > 0:
        if leveled_up_any:
            profile.refresh_from_db()
            messages.success(
                request,
                f'[ SYSTEM ] LEVEL UP! Dopamine streak awarded +{total_xp_gained} XP. Now Level {profile.level}!',
            )
        else:
            messages.success(request, f'[ SYSTEM ] Dopamine streak bonus: +{total_xp_gained} XP!')
    total_saved = sum(h.total_money_saved for h in habits)
    existing_types = set(habits.exclude(habit_type='OTHER').values_list('habit_type', flat=True))
    form = DopamineHabitForm()
    form.fields['habit_type'].choices = [
        (code, label) for code, label in DopamineHabit.HABIT_CHOICES if code not in existing_types
    ]
    return render(
        request,
        'tracker/dopamine.html',
        {
            'profile': profile,
            'habits': habits,
            'total_saved': total_saved,
            'form': form,
        },
    )


@login_required
def dopamine_create(request):
    if request.method == 'POST':
        form = DopamineHabitForm(request.POST)
        if form.is_valid():
            habit = form.save(commit=False)
            habit.user = request.user
            habit.save()
            messages.success(request, f'[ SYSTEM ] Dopamine control started: {habit}.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_reset(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.start_date = timezone.localdate()
        habit.save()
        messages.info(request, f'[ SYSTEM ] Streak reset for {habit}. Stay strong, Hunter!')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def dopamine_delete(request, pk):
    habit = get_object_or_404(DopamineHabit, pk=pk, user=request.user)
    if request.method == 'POST':
        habit.delete()
        messages.info(request, '[ SYSTEM ] Habit removed.')
    return redirect('dopamine_list')


@login_required
def vault_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    items = VaultItem.objects.filter(user=request.user)
    return render(request, 'tracker/vault.html', {'profile': profile, 'items': items, 'form': VaultItemForm()})


@login_required
def vault_create(request):
    if request.method == 'POST':
        form = VaultItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, f'[ SYSTEM ] Saved to Vault: {item.title}.')
    return redirect('vault_list')


@login_required
def vault_delete(request, pk):
    item = get_object_or_404(VaultItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        messages.info(request, '[ SYSTEM ] Vault item removed.')
    return redirect('vault_list')


@login_required
def notes_list(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    notes = PlayerNote.objects.filter(user=request.user)
    return render(request, 'tracker/notes.html', {'profile': profile, 'notes': notes, 'form': PlayerNoteForm()})


@login_required
def note_create(request):
    if request.method == 'POST':
        form = PlayerNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.user = request.user
            note.save()
            messages.success(request, f'[ SYSTEM ] Note saved: {note.title}.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')


@login_required
def note_delete(request, pk):
    note = get_object_or_404(PlayerNote, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        messages.info(request, '[ SYSTEM ] Note deleted.')
    return redirect('notes_list')


@login_required
def compare_view(request):
    profile, _ = HunterProfile.objects.get_or_create(user=request.user)
    versions = SelfVersion.objects.filter(user=request.user)

    income_total = (
        Transaction.objects.filter(user=request.user, transaction_type='INCOME')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    expense_total = (
        Transaction.objects.filter(user=request.user, transaction_type='EXPENSE')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    current_balance = income_total - expense_total
    last_weight = TrainingSession.objects.filter(user=request.user, weight_kg__isnull=False).first()
    current_weight = last_weight.weight_kg if last_weight else None
    completed_quests = Objective.objects.filter(user=request.user, is_completed=True).count()
    current_skills = min(100, 30 + profile.level * 5 + completed_quests * 3)
    current_books = LearningLog.objects.filter(user=request.user, medium='BOOK').count()
    total_learnings = LearningLog.objects.filter(user=request.user).count()
    current_knowledge = min(100, 25 + total_learnings * 8 + current_books * 5)
    dopamine_days = sum(h.days_clean for h in DopamineHabit.objects.filter(user=request.user))
    current_self_control = min(100, 30 + dopamine_days * 2)
    current_communication = min(100, 35 + profile.level * 4)

    past_version = versions.filter(version_type='PAST').first()
    future_version = versions.filter(version_type='FUTURE').first()

    return render(
        request,
        'tracker/compare.html',
        {
            'profile': profile,
            'versions': versions,
            'current_balance': current_balance,
            'current_weight': current_weight,
            'current_skills': current_skills,
            'current_books': current_books,
            'current_knowledge': current_knowledge,
            'current_self_control': current_self_control,
            'current_communication': current_communication,
            'past_version': past_version,
            'future_version': future_version,
            'form': SelfVersionForm(),
        },
    )


@login_required
def compare_create(request):
    if request.method == 'POST':
        form = SelfVersionForm(request.POST)
        if form.is_valid():
            v = form.save(commit=False)
            v.user = request.user
            v.save()
            messages.success(request, f'[ SYSTEM ] Time-Shift snapshot saved: {v}.')
    return redirect('compare_view')


@login_required
def compare_delete(request, pk):
    v = get_object_or_404(SelfVersion, pk=pk, user=request.user)
    if request.method == 'POST':
        v.delete()
        messages.info(request, '[ SYSTEM ] Snapshot deleted.')
    return redirect('compare_view')
