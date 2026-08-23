from rest_framework import permissions


class IsAdminOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if not request.user:
            return False
        if not request.user.is_authenticated:
            return False

        if request.method in permissions.SAFE_METHODS:
            return True
        if request.user.is_staff:
            return True

        return False
