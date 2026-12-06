from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):

    age = models.IntegerField(blank=True, null=True)
    last_name = models.CharField(max_length=100, blank=True)
    first_name = models.CharField(max_length=100, blank=True)
    father_name = models.CharField(max_length=100, blank=True)
    phone_number = models.CharField(max_length=11, blank=True)
    personal_code = models.CharField(max_length=10, blank=True)
    father_phone_number = models.CharField(max_length=11, blank=True)

    def __str__(self):
        return f"{self.username}"

