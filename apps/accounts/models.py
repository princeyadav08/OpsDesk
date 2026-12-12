from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """OpsDesk ka custom user model.

    Abhi ye Django ke default user jaisa hi hai, par hum ise pehle din se
    alag bana rahe hain taaki baad mein bina dikkat ke nayi fields jod sakein.
    """