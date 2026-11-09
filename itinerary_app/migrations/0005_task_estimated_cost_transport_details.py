from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('itinerary_app', '0004_alter_transportation_mode'),
    ]

    operations = [
        migrations.AddField(
            model_name='task',
            name='estimated_cost',
            field=models.DecimalField(decimal_places=2, default=0, max_digits=10),
        ),
        migrations.AddField(
            model_name='transportation',
            name='arrival_time',
            field=models.TimeField(null=True),
        ),
        migrations.AddField(
            model_name='transportation',
            name='departure_time',
            field=models.TimeField(null=True),
        ),
        migrations.AddField(
            model_name='transportation',
            name='end_location_name',
            field=models.CharField(default='', max_length=200),
        ),
        migrations.AddField(
            model_name='transportation',
            name='start_location_name',
            field=models.CharField(default='', max_length=200),
        ),
    ]
