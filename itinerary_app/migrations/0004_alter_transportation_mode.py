from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('itinerary_app', '0003_day_accommodation'),
    ]

    operations = [
        migrations.AlterField(
            model_name='transportation',
            name='mode',
            field=models.CharField(choices=[('flight', 'Flight'), ('coach', 'Coach'), ('train', 'Train'), ('bus', 'Bus'), ('ferry', 'Ferry'), ('driving', 'Driving'), ('walking', 'Walking'), ('others', 'Others')], max_length=50),
        ),
    ]
