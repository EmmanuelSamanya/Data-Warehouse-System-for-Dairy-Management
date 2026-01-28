import os
import csv
import json
import pandas as pd
from datetime import date
from django.conf import settings
from django.db import transaction
from core.models import StagingRaw, Farmer, Delivery, User, DimFarmer, DimUser, DimDate, FactDelivery, RejectedUpload, Payment

def _make_json_serializable(obj):
    """Convert date/datetime objects to ISO strings for JSON serialization."""
    if isinstance(obj, date):
        return obj.isoformat()
    elif isinstance(obj, dict):
        return {k: _make_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [_make_json_serializable(item) for item in obj]
    return obj

def ensure_media_dir():
    media = getattr(settings, 'MEDIA_ROOT', None)
    if not media:
        media = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'media')
    os.makedirs(media, exist_ok=True)
    return media

def save_rejected_csv(rejected_df: pd.DataFrame, filename: str, sheet_name: str = '') -> str:
    """
    Save rejected dataframe to MEDIA_ROOT/errors_<timestamp>_<filename>.csv
    Returns relative path (to MEDIA_ROOT) saved in DB.
    """
    media = ensure_media_dir()
    import time
    ts = int(time.time())
    safe_name = filename.replace(' ', '_').replace('.xlsx', '').replace('.xls', '').replace('.csv', '')
    if sheet_name:
        outname = f"errors_{ts}_{safe_name}_{sheet_name}.csv"
    else:
        outname = f"errors_{ts}_{safe_name}.csv"
    outpath = os.path.join(media, outname)
    # Ensure error_reason column exists
    if 'error_reason' not in rejected_df.columns:
        rejected_df['error_reason'] = 'rejected'
    rejected_df.to_csv(outpath, index=False, quoting=csv.QUOTE_NONNUMERIC)
    return outname  # store filename relative to MEDIA_ROOT


# --- Sheet-specific loaders ---

@transaction.atomic
def load_user_sheet(clean_df: pd.DataFrame, rejected_df: pd.DataFrame, filename: str, source: str = 'upload'):
    """Load User sheet data into the User model and DimUser warehouse table."""
    total_rows = len(clean_df) + len(rejected_df)
    
    # Save to staging for audit (convert dates to ISO strings for JSON)
    for rec in clean_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))
    for rec in rejected_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))
    
    # Save rejected to CSV
    rejected_file = None
    if len(rejected_df) > 0:
        rejected_file = save_rejected_csv(rejected_df, filename, 'User')
        RejectedUpload.objects.create(
            filename=filename,
            source=source,
            error_file=rejected_file,
            total_rows=total_rows,
            rejected_rows=len(rejected_df)
        )
    
    # Load clean rows into User table and warehouse DimUser
    for _, row in clean_df.iterrows():
        user_obj, created = User.objects.get_or_create(
            email=row['email'],
            defaults={
                'name': row['name'],
                'role': row['role'],
                'uid': row['uid']
            }
        )
        
        # Also create/update DimUser warehouse record
        DimUser.objects.update_or_create(
            user_id=user_obj.id,
            defaults={
                'name': user_obj.name,
                'role': user_obj.role
            }
        )
    
    return {
        'total_rows': total_rows,
        'loaded_rows': len(clean_df),
        'rejected_rows': len(rejected_df),
        'rejected_file': rejected_file,
        'sheet': 'User'
    }


@transaction.atomic
def load_farmer_sheet(clean_df: pd.DataFrame, rejected_df: pd.DataFrame, filename: str, source: str = 'upload'):
    """Load Farmer sheet data into the Farmer model and DimFarmer warehouse table."""
    total_rows = len(clean_df) + len(rejected_df)
    
    # Save to staging for audit (convert dates to ISO strings for JSON)
    for rec in clean_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))
    for rec in rejected_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))
    
    # Save rejected to CSV
    rejected_file = None
    if len(rejected_df) > 0:
        rejected_file = save_rejected_csv(rejected_df, filename, 'Farmer')
        RejectedUpload.objects.create(
            filename=filename,
            source=source,
            error_file=rejected_file,
            total_rows=total_rows,
            rejected_rows=len(rejected_df)
        )
    
    # Load clean rows into Farmer table and warehouse DimFarmer
    for _, row in clean_df.iterrows():
        farmer_obj, created = Farmer.objects.get_or_create(
            name=row['name'],
            defaults={
                'phone': row.get('phone'),
                'account_status': row.get('account_status', 'Active')
            }
        )
        
        # Update phone if it was None and now we have data
        if not created and row.get('phone') and not farmer_obj.phone:
            farmer_obj.phone = row.get('phone')
            farmer_obj.save()
        
        # Also create/update DimFarmer warehouse record with phone data
        DimFarmer.objects.update_or_create(
            farmer_id=farmer_obj.id,
            defaults={
                'name': farmer_obj.name,
                'phone': farmer_obj.phone,
                'account_status': farmer_obj.account_status
            }
        )
    
    return {
        'total_rows': total_rows,
        'loaded_rows': len(clean_df),
        'rejected_rows': len(rejected_df),
        'rejected_file': rejected_file,
        'sheet': 'Farmer'
    }


@transaction.atomic
def load_payment_sheet(clean_df: pd.DataFrame, rejected_df: pd.DataFrame, filename: str, source: str = 'upload'):
    """Load Payment sheet data into the Payment model."""
    total_rows = len(clean_df) + len(rejected_df)
    
    # Save to staging for audit (convert dates to ISO strings for JSON)
    for rec in clean_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))
    for rec in rejected_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))
    
    # Save rejected to CSV
    rejected_file = None
    if len(rejected_df) > 0:
        rejected_file = save_rejected_csv(rejected_df, filename, 'Payment')
        RejectedUpload.objects.create(
            filename=filename,
            source=source,
            error_file=rejected_file,
            total_rows=total_rows,
            rejected_rows=len(rejected_df)
        )
    
    # Load clean rows into Payment table (and update DimUser if needed)
    for _, row in clean_df.iterrows():
        # Find admin user by name or create fallback
        admin_name = row['admin']
        admin_obj = User.objects.filter(name=admin_name).first()
        if not admin_obj:
            admin_obj = User.objects.first()
            if not admin_obj:
                admin_obj = User.objects.create(name='system admin', email='admin@local', role='Admin', uid='admin_sys')
        
        # Ensure admin is in DimUser warehouse
        DimUser.objects.update_or_create(
            user_id=admin_obj.id,
            defaults={
                'name': admin_obj.name,
                'role': admin_obj.role
            }
        )
        
        Payment.objects.create(
            admin=admin_obj,
            start_date=row['start_date'],
            end_date=row['end_date'],
            total_amount=row['total_amount'],
            status=row['status']
        )
    
    return {
        'total_rows': total_rows,
        'loaded_rows': len(clean_df),
        'rejected_rows': len(rejected_df),
        'rejected_file': rejected_file,
        'sheet': 'Payment'
    }

@transaction.atomic
def load_all(clean_df: pd.DataFrame, rejected_df: pd.DataFrame, filename: str, source: str = 'upload'):
    """
    Load only clean_df into the operational DB and warehouse.
    Save rejected_df to CSV and create RejectedUpload record.
    Also store all records to staging_raw (for traceability) — optional.
    """
    total_rows = (len(clean_df) + len(rejected_df))
    # Save to staging for audit (convert dates to ISO strings for JSON)
    for rec in clean_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))
    for rec in rejected_df.to_dict(orient='records'):
        StagingRaw.objects.create(filename=filename, source=source, data=_make_json_serializable(rec))

    # Save rejected_df to CSV file and record RejectedUpload
    rejected_file_relative = None
    if len(rejected_df) > 0:
        rejected_file_relative = save_rejected_csv(rejected_df, filename)
        RejectedUpload.objects.create(
            filename=filename,
            source=source,
            error_file=rejected_file_relative,
            total_rows=total_rows,
            rejected_rows=len(rejected_df)
        )

    # Now load clean_df into operational tables and warehouse
    for _, row in clean_df.iterrows():
        # Upsert Farmer by name (you may change to unique ID later)
        farmer_name = row.get('farmer_name')
        phone = row.get('phone')
        farmer_obj, created = Farmer.objects.get_or_create(name=farmer_name, defaults={'phone': phone})

        if not created and phone and (not farmer_obj.phone):
            farmer_obj.phone = phone
            farmer_obj.save()

        # Operator lookup by email or name; require operator for Delivery model
        operator_obj = None
        op_email = row.get('operator_email')
        op_name = row.get('operator_name')
        if op_email:
            operator_obj = User.objects.filter(email=op_email).first()
        if not operator_obj and op_name:
            operator_obj = User.objects.filter(name=op_name).first()
        if not operator_obj:
            # fallback to first user or create a system operator
            operator_obj = User.objects.first()
            if not operator_obj:
                operator_obj = User.objects.create(name='system operator', email='system@local', role='Operator', uid='system')

        # Delivery operational record
        delivery_date = row.get('date')
        quantity = row.get('quantity') or 0
        quality = row.get('quality_grade')
        amount = row.get('amount') or 0

        Delivery.objects.create(
            farmer=farmer_obj,
            date=delivery_date,
            quantity=quantity,
            quality_grade=quality,
            amount=amount,
            operator=operator_obj
        )

        # Warehouse dims & fact upsert
        dfarm, _ = DimFarmer.objects.get_or_create(
            name=farmer_obj.name,
            defaults={'farmer_id': farmer_obj.id, 'phone': farmer_obj.phone, 'account_status': farmer_obj.account_status}
        )

        duser = None
        if operator_obj:
            duser, _ = DimUser.objects.get_or_create(
                name=operator_obj.name,
                defaults={'user_id': operator_obj.id, 'role': operator_obj.role}
            )

        if delivery_date:
            DimDate.objects.get_or_create(
                date_key=delivery_date,
                defaults={'year': delivery_date.year, 'month': delivery_date.month, 'day': delivery_date.day}
            )

        FactDelivery.objects.create(
            farmer=dfarm,
            operator=duser,
            date=delivery_date,
            quantity=quantity,
            quality_grade=quality,
            amount=amount
        )

    return {
        'total_rows': total_rows,
        'loaded_rows': len(clean_df),
        'rejected_rows': len(rejected_df),
        'rejected_file': rejected_file_relative
    }
