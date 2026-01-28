from rest_framework import serializers
from .models import StagingRaw

class StagingRawSerializer(serializers.ModelSerializer):
    class Meta:
        model = StagingRaw
        fields = '__all__'
