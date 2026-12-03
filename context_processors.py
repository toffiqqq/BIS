from .models import PickupPoint

SESSION_KEY = 'pickup_point_id'


def get_pickup_point(request):
    """Выбранный пункт выдачи: у пользователя в профиле, у гостя в сессии."""
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        return user.pickup_point
    point_id = request.session.get(SESSION_KEY)
    if point_id:
        return PickupPoint.objects.filter(pk=point_id).first()
    return None


def pickup(request):
    return {'current_pickup': get_pickup_point(request)}
