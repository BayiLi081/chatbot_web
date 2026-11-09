from django.db import models
from django.contrib.auth.models import User # For future authentication, for now it can be null=True

class Place(models.Model):
    name = models.CharField(max_length=200)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    visited_on = models.DateField(null=True, blank=True)
    activities = models.TextField(blank=True)
    impression = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return self.name

class Itinerary(models.Model):
    STATUS_CHOICES = [
        ('city_planning', 'City Planning'),
        ('task_planning', 'Task Planning'),
    ]
    name = models.CharField(max_length=200)
    travel_dates = models.CharField(max_length=200, blank=True)
    travelers = models.CharField(max_length=200, blank=True)
    overview = models.TextField(blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='city_planning')

    def __str__(self):
        return self.name

class City(models.Model):
    itinerary = models.ForeignKey(Itinerary, on_delete=models.CASCADE, related_name='cities')
    name = models.CharField(max_length=100)
    days_spent = models.PositiveIntegerField(default=1)
    order = models.PositiveIntegerField(default=0) # To maintain order of cities

    class Meta:
        ordering = ['order']
        verbose_name_plural = "cities"

    def __str__(self):
        return f"{self.name} ({self.itinerary.name})"

class Day(models.Model):
    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name='days')
    day_number = models.PositiveIntegerField()
    accommodation_name = models.CharField(max_length=200, blank=True)
    accommodation_address = models.TextField(blank=True)
    accommodation_notes = models.TextField(blank=True)
    accommodation_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    accommodation_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    accommodation_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ['day_number']
        unique_together = ('city', 'day_number')

    def __str__(self):
        return f"Day {self.day_number} in {self.city.name}"

    @property
    def has_accommodation_details(self):
        return (
            bool(self.accommodation_name.strip())
            or bool(self.accommodation_address.strip())
            or bool(self.accommodation_notes.strip())
            or self.accommodation_price is not None
            or self.accommodation_latitude is not None
            or self.accommodation_longitude is not None
        )

class Task(models.Model):
    TASK_TYPE_CHOICES = [
        ('spot', 'Tourist Spot'),
        ('fb', 'Food & Beverage'),
        ('transport', 'Transportation'),
    ]
    day = models.ForeignKey(Day, on_delete=models.CASCADE, related_name='tasks')
    description = models.TextField(blank=True, null=True)
    task_type = models.CharField(max_length=10, choices=TASK_TYPE_CHOICES)
    order = models.PositiveIntegerField(default=0)
    estimated_cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"{self.task_type.capitalize()} on {self.day}"

class TouristSpot(Task):
    name = models.CharField(max_length=200)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    address = models.TextField(blank=True, null=True)

class FandB(Task):
    name = models.CharField(max_length=200)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    address = models.TextField(blank=True, null=True)

class Transportation(Task):
    MODE_CHOICES = [
        ('flight', 'Flight'),
        ('coach', 'Coach'),
        ('train', 'Train'),
        ('bus', 'Bus'),
        ('ferry', 'Ferry'),
        ('driving', 'Driving'),
        ('walking', 'Walking'),
        ('others', 'Others'),
    ]

    start_latitude = models.DecimalField(max_digits=9, decimal_places=6)
    start_longitude = models.DecimalField(max_digits=9, decimal_places=6)
    end_latitude = models.DecimalField(max_digits=9, decimal_places=6)
    end_longitude = models.DecimalField(max_digits=9, decimal_places=6)
    start_location_name = models.CharField(max_length=200, default='')
    end_location_name = models.CharField(max_length=200, default='')
    departure_time = models.TimeField(null=True, blank=True)
    arrival_time = models.TimeField(null=True, blank=True)
    mode = models.CharField(max_length=50, choices=MODE_CHOICES)
    transportation_mode_id = models.CharField(max_length=100, blank=True, default='')


class CandidateTask(models.Model):
    TASK_TYPE_CHOICES = Task.TASK_TYPE_CHOICES

    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name='candidate_tasks')
    task_type = models.CharField(max_length=10, choices=TASK_TYPE_CHOICES)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    estimated_cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    address = models.TextField(blank=True)
    mode = models.CharField(max_length=50, choices=Transportation.MODE_CHOICES, blank=True)
    transportation_mode_id = models.CharField(max_length=100, blank=True, default='')
    start_location_name = models.CharField(max_length=200, blank=True)
    end_location_name = models.CharField(max_length=200, blank=True)
    departure_time = models.TimeField(null=True, blank=True)
    arrival_time = models.TimeField(null=True, blank=True)
    start_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    start_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    end_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    end_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'pk']

    def __str__(self):
        return f"{self.name} candidate for {self.city.name}"

    @property
    def has_place_coordinates(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def has_transport_coordinates(self):
        return (
            self.start_latitude is not None
            and self.start_longitude is not None
            and self.end_latitude is not None
            and self.end_longitude is not None
        )
