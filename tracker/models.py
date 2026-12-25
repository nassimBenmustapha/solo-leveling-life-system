from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class HunterProfile(models.Model):
    """Stores the player's Solo Leveling style progression: level, XP, and rank."""

    CURRENCY_CHOICES = [
        ('TND', 'Dinar Tounsi (DT)'),
        ('USD', 'US Dollar ($)'),
        ('EUR', 'Euro (€)'),
        ('GBP', 'British Pound (£)'),
    ]

    CURRENCY_SYMBOLS = {
        'TND': 'DT',
        'USD': '$',
        'EUR': '€',
        'GBP': '£',
    }

    THEME_CHOICES = [
        ('CYAN', 'System Cyan (Default)'),
        ('PURPLE', 'Shadow Monarch Purple'),
        ('CRIMSON', 'Blood Red'),
        ('GOLD', 'National Rank Gold'),
        ('EMERALD', 'Emerald'),
    ]

    THEME_COLORS = {
        'CYAN': ('#00e5ff', 'rgba(0, 229, 255, 0.22)', 'rgba(0, 229, 255, 0.45)'),
        'PURPLE': ('#b5179e', 'rgba(181, 23, 158, 0.25)', 'rgba(181, 23, 158, 0.5)'),
        'CRIMSON': ('#ff3b5c', 'rgba(255, 59, 92, 0.25)', 'rgba(255, 59, 92, 0.5)'),
        'GOLD': ('#ffd166', 'rgba(255, 209, 102, 0.25)', 'rgba(255, 209, 102, 0.5)'),
        'EMERALD': ('#00f59b', 'rgba(0, 245, 155, 0.22)', 'rgba(0, 245, 155, 0.45)'),
    }

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='hunter_profile')
    level = models.PositiveIntegerField(default=1)
    xp = models.PositiveIntegerField(default=0)
    daily_budget = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=5, choices=CURRENCY_CHOICES, default='TND')
    theme = models.CharField(max_length=12, choices=THEME_CHOICES, default='CYAN')
    background_image = models.FileField(upload_to='backgrounds/', blank=True, null=True)
    bg_size = models.CharField(max_length=20, default='cover')
    bg_position = models.CharField(max_length=20, default='center')
    bg_style = models.CharField(max_length=20, default='BOTH')
    enable_quests = models.BooleanField(default=True)
    enable_training = models.BooleanField(default=True)
    enable_learning = models.BooleanField(default=True)
    enable_finance = models.BooleanField(default=True)
    enable_dopamine = models.BooleanField(default=True)
    enable_vault = models.BooleanField(default=True)
    enable_notes = models.BooleanField(default=True)
    enable_compare = models.BooleanField(default=True)
    preferred_sports = models.CharField(max_length=200, blank=True, default='')
    preferred_categories = models.CharField(max_length=200, blank=True, default='')

    @property
    def theme_palette(self):
        return self.THEME_COLORS.get(self.theme, self.THEME_COLORS['CYAN'])

    @property
    def sports_list(self):
        return [s for s in self.preferred_sports.split(',') if s]

    @property
    def categories_list(self):
        return [c for c in self.preferred_categories.split(',') if c]

    @property
    def currency_symbol(self) -> str:
        return self.CURRENCY_SYMBOLS.get(self.currency, 'DT')

    @property
    def monthly_budget(self):
        return self.daily_budget * 30

    def __str__(self):
        return f"{self.user.username} (Lv.{self.level} {self.rank}-Rank)"

    @property
    def xp_to_next_level(self) -> int:
        return self.level * 100

    @property
    def xp_percentage(self) -> int:
        needed = self.xp_to_next_level
        if needed <= 0:
            return 0
        return min(100, int((self.xp / needed) * 100))

    @property
    def rank(self) -> str:
        if self.level >= 50:
            return 'S'
        if self.level >= 35:
            return 'A'
        if self.level >= 20:
            return 'B'
        if self.level >= 10:
            return 'C'
        if self.level >= 5:
            return 'D'
        return 'E'

    @property
    def title(self) -> str:
        titles = {
            'E': 'Awakened Novice',
            'D': 'Dungeon Runner',
            'C': 'Iron-Willed Hunter',
            'B': 'Shadow Vanguard',
            'A': 'National-Level Contender',
            'S': 'Shadow Monarch',
        }
        return titles.get(self.rank, 'Awakened Novice')

    def add_xp(self, amount: int) -> bool:
        """Add XP and level up as many times as needed. Returns True if leveled up."""
        leveled_up = False
        self.xp += max(0, amount)
        while self.xp >= self.xp_to_next_level:
            self.xp -= self.xp_to_next_level
            self.level += 1
            leveled_up = True
        self.save()
        return leveled_up


class Objective(models.Model):
    """A life objective / quest that rewards XP upon completion."""

    CATEGORY_CHOICES = [
        ('STRENGTH', 'Strength (Fitness)'),
        ('INTELLIGENCE', 'Intelligence (Learning)'),
        ('AGILITY', 'Agility (Productivity)'),
        ('VITALITY', 'Vitality (Health)'),
        ('FINANCE', 'Finance (Wealth)'),
        ('DAILY', 'Daily Quest'),
    ]

    DIFFICULTY_CHOICES = [
        ('E', 'E-Rank (+25 XP)'),
        ('D', 'D-Rank (+50 XP)'),
        ('C', 'C-Rank (+100 XP)'),
        ('B', 'B-Rank (+200 XP)'),
        ('A', 'A-Rank (+400 XP)'),
        ('S', 'S-Rank (+800 XP)'),
    ]

    DIFFICULTY_XP = {
        'E': 25,
        'D': 50,
        'C': 100,
        'B': 200,
        'A': 400,
        'S': 800,
    }

    HORIZON_CHOICES = [
        ('SHORT', 'Short-Term (Daily / Weekly)'),
        ('MEDIUM', 'Medium-Term (3-6 Months)'),
        ('LONG_2Y', 'Long-Term (2 Years)'),
        ('LONG_5Y', 'Long-Term (5 Years)'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='objectives')
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='DAILY')
    horizon = models.CharField(max_length=10, choices=HORIZON_CHOICES, default='SHORT')
    difficulty = models.CharField(max_length=2, choices=DIFFICULTY_CHOICES, default='E')
    xp_reward = models.PositiveIntegerField(default=25)
    is_completed = models.BooleanField(default=False)
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['is_completed', '-created_at']

    def __str__(self):
        return f"[{self.difficulty}-Rank] {self.title}"

    def save(self, *args, **kwargs):
        if not self.pk or self.xp_reward == 0:
            self.xp_reward = self.DIFFICULTY_XP.get(self.difficulty, 25)
        super().save(*args, **kwargs)

    def complete(self) -> bool:
        """Mark objective as completed and award XP to the user's HunterProfile."""
        if self.is_completed:
            return False
        self.is_completed = True
        self.completed_at = timezone.now()
        self.save()
        profile, _ = HunterProfile.objects.get_or_create(user=self.user)
        return profile.add_xp(self.xp_reward)


class Transaction(models.Model):
    """Income or expense entry for money tracking."""

    TYPE_CHOICES = [
        ('INCOME', 'Income (+)'),
        ('EXPENSE', 'Expense (-)'),
    ]

    CATEGORY_CHOICES = [
        ('SALARY', 'Salary'),
        ('FREELANCE', 'Freelance / Side Quest'),
        ('INVESTMENT', 'Investment'),
        ('FOOD', 'Food & Rations'),
        ('GEAR', 'Gear & Upgrades'),
        ('BILLS', 'Bills & Housing'),
        ('OTHER', 'Other'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='transactions')
    title = models.CharField(max_length=160)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    transaction_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='EXPENSE')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='OTHER')
    date = models.DateField(default=timezone.localdate)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        sign = '+' if self.transaction_type == 'INCOME' else '-'
        return f"{self.title}: {sign}${self.amount}"


class TrainingSession(models.Model):
    """Tracks sports, gym splits, rest days, sleep (8h), and nutrition (makla)."""

    SPORT_CHOICES = [
        ('GYM', 'Gym / Musculation'),
        ('FOOTBALL', 'Football'),
        ('TENNIS', 'Tennis'),
        ('CARDIO', 'Cardio / Running'),
        ('REST', 'Rest Day (Nhar Raha)'),
        ('OTHER', 'Other Sport'),
    ]

    FOCUS_CHOICES = [
        ('CHEST', 'Chest (Zder)'),
        ('BACK', 'Back (Dhhar)'),
        ('LEGS', 'Legs (Sa9in)'),
        ('SHOULDERS', 'Shoulders & Arms'),
        ('FULL_BODY', 'Full Body'),
        ('MATCH', 'Match / Practice'),
        ('RECOVERY', 'Rest & Recovery (Raha)'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='trainings')
    sport = models.CharField(max_length=20, choices=SPORT_CHOICES, default='GYM')
    focus_area = models.CharField(max_length=20, choices=FOCUS_CHOICES, default='CHEST')
    duration_minutes = models.PositiveIntegerField(default=60)
    weight_kg = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True, verbose_name='Weight (kg)')
    height_cm = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True, verbose_name='Height (cm)')
    sleep_hours = models.DecimalField(max_digits=4, decimal_places=1, default=8.0)
    diet_on_track = models.BooleanField(default=True, verbose_name='Clean Diet (Makla)')
    notes = models.TextField(blank=True)
    xp_reward = models.PositiveIntegerField(default=35)
    date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"{self.get_sport_display()} - {self.get_focus_area_display()} ({self.date})"

    def calculate_xp(self) -> int:
        xp = 20 if self.sport == 'REST' else 35
        if self.sleep_hours >= 8:
            xp += 10
        if self.diet_on_track:
            xp += 10
        return xp


class LearningLog(models.Model):
    """Tracks books, podcasts, courses, and new information learned."""

    MEDIUM_CHOICES = [
        ('BOOK', 'Book'),
        ('PODCAST', 'Podcast'),
        ('COURSE', 'Course / Tutorial'),
        ('ARTICLE', 'Article / Research'),
        ('VIDEO', 'Video / Talk'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='learnings')
    medium = models.CharField(max_length=20, choices=MEDIUM_CHOICES, default='BOOK')
    title = models.CharField(max_length=180)
    key_takeaways = models.TextField(verbose_name='New Information Learned')
    resource_url = models.URLField(blank=True, verbose_name='Link URL')
    resource_file = models.FileField(upload_to='learning_files/', blank=True, null=True, verbose_name='Upload File (PDF/Book)')
    duration_minutes = models.PositiveIntegerField(default=30)
    xp_reward = models.PositiveIntegerField(default=30)
    date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"[{self.get_medium_display()}] {self.title}"


class DopamineHabit(models.Model):
    """Tracks dopamine control (e.g. No Smoking, No Coffee, No Social Media) with streak & money saved."""

    HABIT_CHOICES = [
        ('SMOKING', 'No Smoking (Nahi Dokhan)'),
        ('COFFEE', 'Reduce Coffee (Na9es 9ahwa)'),
        ('SOCIAL_MEDIA', 'No Social Media'),
        ('SUGAR', 'Reduce Sugar (Na9es Sokkor)'),
        ('GAMING', 'No Gaming'),
        ('OTHER', 'Other Habit'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='dopamine_habits')
    habit_type = models.CharField(max_length=20, choices=HABIT_CHOICES, default='SMOKING')
    custom_name = models.CharField(max_length=120, blank=True, verbose_name='Custom Name (Optional)')
    start_date = models.DateField(default=timezone.localdate)
    last_xp_awarded_date = models.DateField(null=True, blank=True)
    daily_money_saved = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-start_date', '-created_at']

    def __str__(self):
        return self.custom_name or self.get_habit_type_display()

    @property
    def days_clean(self) -> int:
        delta = (timezone.localdate() - self.start_date).days
        return max(0, delta)

    @property
    def total_money_saved(self):
        return self.days_clean * self.daily_money_saved

    def claim_daily_xp(self) -> tuple[int, bool]:
        """Award 15 XP per day passed since last claim. Returns (xp_gained, leveled_up)."""
        today = timezone.localdate()
        ref_date = self.last_xp_awarded_date or self.start_date
        days_to_award = (today - ref_date).days
        if days_to_award <= 0:
            return 0, False
        xp_gained = days_to_award * 15
        self.last_xp_awarded_date = today
        self.save()
        profile, _ = HunterProfile.objects.get_or_create(user=self.user)
        leveled_up = profile.add_xp(xp_gained)
        return xp_gained, leveled_up


class VaultItem(models.Model):
    """Shortcuts for motivation, learning, or discipline (links, images, videos)."""

    TYPE_CHOICES = [
        ('LINK', 'Link / Shortcut'),
        ('IMAGE', 'Motivation Image'),
        ('VIDEO', 'Video'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='vault_items')
    title = models.CharField(max_length=160)
    item_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='LINK')
    url = models.URLField(blank=True)
    file = models.FileField(upload_to='vault_files/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_item_type_display()}] {self.title}"


class PlayerNote(models.Model):
    """Motivation text and personal notes."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notes')
    title = models.CharField(max_length=160)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class SelfVersion(models.Model):
    """Past (-X years) or Future (+X years) self snapshot for comparison."""

    VERSION_CHOICES = [
        ('PAST', 'Past Self (-X Years)'),
        ('FUTURE', 'Future Self (+X Years)'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='self_versions')
    version_type = models.CharField(max_length=10, choices=VERSION_CHOICES, default='FUTURE')
    years_offset = models.PositiveIntegerField(default=2, verbose_name='Years (-/+)')
    label = models.CharField(max_length=120, verbose_name='Version Name')
    level = models.PositiveIntegerField(default=10)
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    weight_kg = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    skills_score = models.PositiveIntegerField(default=60, verbose_name='Skills Score (0-100)')
    books_read = models.PositiveIntegerField(default=0, verbose_name='Books Read')
    knowledge_score = models.PositiveIntegerField(default=50, verbose_name='Knowledge Score (0-100)')
    self_control_score = models.PositiveIntegerField(default=50, verbose_name='Self-Control Score (0-100)')
    communication_score = models.PositiveIntegerField(default=50, verbose_name='Network & Communication (0-100)')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['version_type', 'years_offset', '-created_at']

    def __str__(self):
        sign = '-' if self.version_type == 'PAST' else '+'
        return f"{self.label} ({sign}{self.years_offset}y)"
