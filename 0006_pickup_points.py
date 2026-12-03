import datetime

from django.db import migrations, models
import django.db.models.deletion

# Пункты выдачи в Алматы: (адрес, открытие, закрытие).
POINTS = [
    ('ул. Толе би, 59', (9, 0), (21, 0)),
    ('пр. Абая, 44', (8, 0), (22, 0)),
    ('пр. Достык, 97', (10, 0), (20, 0)),
    ('ул. Сатпаева, 30', (9, 0), (21, 0)),
    ('пр. Аль-Фараби, 77/8', (10, 0), (22, 0)),
    ('ул. Жандосова, 58', (8, 0), (20, 0)),
    ('пр. Райымбека, 221', (9, 0), (23, 0)),
    ('ул. Розыбакиева, 247', (10, 0), (22, 0)),
    ('мкр. Самал-2, 58', (9, 0), (20, 0)),
    ('ул. Тимирязева, 42', (8, 30), (21, 30)),
]


def create_points(apps, schema_editor):
    PickupPoint = apps.get_model('marketplace', 'PickupPoint')
    for address, (oh, om), (ch, cm) in POINTS:
        PickupPoint.objects.get_or_create(
            address=address,
            defaults={'opens': datetime.time(oh, om), 'closes': datetime.time(ch, cm)})


def delete_points(apps, schema_editor):
    apps.get_model('marketplace', 'PickupPoint').objects.filter(
        address__in=[p[0] for p in POINTS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('marketplace', '0005_phone_item_details_wallet'),
    ]

    operations = [
        migrations.CreateModel(
            name='PickupPoint',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('address', models.CharField(max_length=120, unique=True)),
                ('opens', models.TimeField()),
                ('closes', models.TimeField()),
            ],
            options={'ordering': ['id']},
        ),
        migrations.AddField(
            model_name='user',
            name='pickup_point',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name='users', to='marketplace.pickuppoint'),
        ),
        migrations.RunPython(create_points, delete_points),
    ]
