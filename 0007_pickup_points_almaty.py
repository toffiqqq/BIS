"""Заменяет первые демо-адреса пунктов выдачи на адреса в Алматы.

На новой базе ничего не делает: миграция 0006 уже создаёт алматинские адреса.
На базе, где 0006 успела создать старые адреса, удаляет их (выбор у пользователей
сбрасывается, поле пункта выдачи SET_NULL) и добавляет новые."""
from django.db import migrations


OLD = [
    'ул. Ясеневая, 14', 'пр. Студенческий, 45', 'ул. Звёздная, 7', 'мкр. Солнечный Берег, 21',
    'ул. Кленовая аллея, 3', 'ул. Тихая, 58', 'пр. Северного Сияния, 102', 'ул. Яблоневая, 19',
    'ул. Лазурная, 11', 'бул. Университетский, 6',
]


def replace_points(apps, schema_editor):
    import importlib
    points = importlib.import_module('marketplace.migrations.0006_pickup_points')
    PickupPoint = apps.get_model('marketplace', 'PickupPoint')
    PickupPoint.objects.filter(address__in=OLD).delete()
    points.create_points(apps, schema_editor)


class Migration(migrations.Migration):

    dependencies = [
        ('marketplace', '0006_pickup_points'),
    ]

    operations = [
        migrations.RunPython(replace_points, migrations.RunPython.noop),
    ]
