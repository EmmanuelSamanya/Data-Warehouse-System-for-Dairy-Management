from django.db import models

# --- Operational (unchanged from previous) ---
class User(models.Model):
    ROLE_CHOICES = [('Admin','Admin'),('Operator','Operator'),('Manager','Manager')]
    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    uid = models.CharField(max_length=200, unique=True)

    def __str__(self):
        return f"{self.name} ({self.role})"

class Farmer(models.Model):
    ACCOUNT_STATUS = [('Active','Active'),('Suspended','Suspended'),('Closed','Closed')]
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True, null=True)
    account_status = models.CharField(max_length=20, choices=ACCOUNT_STATUS, default='Active')

    def __str__(self):
        return self.name

class Delivery(models.Model):
    QUALITY_CHOICES = [('A','A'),('B','B'),('C','C')]
    farmer = models.ForeignKey(Farmer, on_delete=models.CASCADE)
    date = models.DateField()
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    quality_grade = models.CharField(max_length=1, choices=QUALITY_CHOICES)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    operator = models.ForeignKey(User, on_delete=models.RESTRICT)

    def __str__(self):
        return f"Delivery {self.id} - {self.farmer.name}"

class Payment(models.Model):
    STATUS = [('Pending','Pending'),('Completed','Completed')]
    admin = models.ForeignKey(User, on_delete=models.RESTRICT, related_name='payments_made')
    start_date = models.DateField()
    end_date = models.DateField()
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS, default='Pending')

    def __str__(self):
        return f"Payment {self.id} - {self.status}"

# --- Staging table for raw uploads ---
class StagingRaw(models.Model):
    filename = models.CharField(max_length=255)
    source = models.CharField(max_length=128, default='upload')
    data = models.JSONField()
    upload_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'staging_raw'

# --- Rejected upload record (new) ---
class RejectedUpload(models.Model):
    filename = models.CharField(max_length=255)
    source = models.CharField(max_length=128, default='upload')
    error_file = models.CharField(max_length=500)  # path relative to MEDIA_ROOT
    total_rows = models.IntegerField()
    rejected_rows = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Rejected: {self.filename} ({self.rejected_rows}/{self.total_rows})"

    class Meta:
        db_table = 'staging_rejected_upload'

# --- Warehouse tables (dimensions and facts) ---
class DimFarmer(models.Model):
    farmer_key = models.AutoField(primary_key=True)
    farmer_id = models.IntegerField(null=True, blank=True)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, null=True, blank=True)
    account_status = models.CharField(max_length=20, null=True, blank=True)

    class Meta:
        db_table = 'warehouse_dim_farmer'

class DimUser(models.Model):
    user_key = models.AutoField(primary_key=True)
    user_id = models.IntegerField(null=True, blank=True)
    name = models.CharField(max_length=150)
    role = models.CharField(max_length=50, null=True, blank=True)

    class Meta:
        db_table = 'warehouse_dim_user'

class DimDate(models.Model):
    date_key = models.DateField(primary_key=True)
    year = models.IntegerField()
    month = models.IntegerField()
    day = models.IntegerField()

    class Meta:
        db_table = 'warehouse_dim_date'

class FactDelivery(models.Model):
    fact_id = models.AutoField(primary_key=True)
    farmer = models.ForeignKey(DimFarmer, on_delete=models.SET_NULL, null=True)
    operator = models.ForeignKey(DimUser, on_delete=models.SET_NULL, null=True)
    date = models.DateField()
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    quality_grade = models.CharField(max_length=1)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = 'warehouse_fact_delivery'
