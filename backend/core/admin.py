from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import User, Farmer, Delivery, Payment, StagingRaw, RejectedUpload, DimFarmer, DimUser, DimDate, FactDelivery

admin.site.register(User)
admin.site.register(Farmer)
admin.site.register(Delivery)
admin.site.register(Payment)
admin.site.register(StagingRaw)
admin.site.register(RejectedUpload)
admin.site.register(DimFarmer)
admin.site.register(DimUser)
admin.site.register(DimDate)
admin.site.register(FactDelivery)

