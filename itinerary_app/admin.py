from django.contrib import admin

from .models import CandidateTask, City, Day, FandB, Itinerary, Task, TouristSpot, Transportation


admin.site.register(Itinerary)
admin.site.register(City)
admin.site.register(Day)
admin.site.register(Task)
admin.site.register(TouristSpot)
admin.site.register(FandB)
admin.site.register(Transportation)
admin.site.register(CandidateTask)
