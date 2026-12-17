from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User

# The "Personal info" section, with the project lead flag added to it.
personal_info = (
    DjangoUserAdmin.fieldsets[0][0],
    {"fields": (*DjangoUserAdmin.fieldsets[0][1]["fields"], "is_project_lead")},
)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    """Where an administrator marks users as project leads."""

    fieldsets = (personal_info, *DjangoUserAdmin.fieldsets[1:])
    list_display = ("username", "email", "is_project_lead", "is_staff", "is_active")
    list_filter = (*DjangoUserAdmin.list_filter, "is_project_lead")
