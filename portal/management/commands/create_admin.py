from django.core.management.base import BaseCommand, CommandError
from portal.models import User


class Command(BaseCommand):
    help = 'Create a new admin account, or promote an existing account to admin.'

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('password', nargs='?', default=None)
        parser.add_argument('full_name', nargs='?', default=None)

    def handle(self, *args, **options):
        email = options['email'].strip().lower()
        password = options['password']
        full_name = options['full_name']

        try:
            user = User.objects.get(email=email)
            user.role = 'admin'
            user.is_staff = True
            user.is_superuser = True
            if password:
                user.set_password(password)
            if full_name:
                user.full_name = full_name
            user.save()
            self.stdout.write(self.style.SUCCESS(f'Promoted existing account "{email}" to admin.'))
        except User.DoesNotExist:
            if not password:
                raise CommandError('Creating a new admin requires a password: create_admin <email> <password> ["Full Name"]')
            User.objects.create_user(
                email=email, password=password, role='admin',
                is_staff=True, is_superuser=True, full_name=full_name or None,
            )
            self.stdout.write(self.style.SUCCESS(f'Created new admin account "{email}".'))
