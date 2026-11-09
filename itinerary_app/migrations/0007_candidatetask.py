from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('itinerary_app', '0006_itinerary_trip_info_day_accommodation_price'),
    ]

    operations = [
        migrations.CreateModel(
            name='CandidateTask',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('task_type', models.CharField(choices=[('spot', 'Tourist Spot'), ('fb', 'Food & Beverage'), ('transport', 'Transportation')], max_length=10)),
                ('name', models.CharField(max_length=200)),
                ('description', models.TextField(blank=True)),
                ('estimated_cost', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('latitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('longitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('address', models.TextField(blank=True)),
                ('mode', models.CharField(blank=True, choices=[('flight', 'Flight'), ('coach', 'Coach'), ('train', 'Train'), ('bus', 'Bus'), ('ferry', 'Ferry'), ('driving', 'Driving'), ('walking', 'Walking'), ('others', 'Others')], max_length=50)),
                ('start_location_name', models.CharField(blank=True, max_length=200)),
                ('end_location_name', models.CharField(blank=True, max_length=200)),
                ('departure_time', models.TimeField(blank=True, null=True)),
                ('arrival_time', models.TimeField(blank=True, null=True)),
                ('start_latitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('start_longitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('end_latitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('end_longitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('order', models.PositiveIntegerField(default=0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('city', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='candidate_tasks', to='itinerary_app.city')),
            ],
            options={
                'ordering': ['order', 'pk'],
            },
        ),
    ]
