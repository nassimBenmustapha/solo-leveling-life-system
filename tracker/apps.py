from django.apps import AppConfig
from django.db.models.signals import post_migrate


def create_default_root_user(sender, **kwargs):
    from django.contrib.auth.models import User
    from .models import HunterProfile

    user, created = User.objects.get_or_create(
        username='root',
        defaults={'is_staff': True, 'is_superuser': True},
    )
    if created:
        user.set_password('root123')
        user.save()
    HunterProfile.objects.get_or_create(user=user)


class TrackerConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'tracker'

    def ready(self):
        post_migrate.connect(create_default_root_user, sender=self)
