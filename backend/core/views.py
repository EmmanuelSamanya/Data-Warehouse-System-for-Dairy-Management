from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import reverse
from .forms import UploadFileForm
from .etl.extractor import extract_file
from .etl.transformer import (validate_and_clean, validate_user_sheet, 
                              validate_farmer_sheet, validate_payment_sheet)
from .etl.loader import (load_all, load_user_sheet, load_farmer_sheet, 
                         load_payment_sheet)
from django.conf import settings
import pandas as pd

def upload_view(request):
    if request.method == 'POST':
        form = UploadFileForm(request.POST, request.FILES)
        if form.is_valid():
            source = form.cleaned_data.get('source') or 'upload'
            f = request.FILES['file']
            try:
                result = extract_file(f)
            except Exception as e:
                messages.error(request, f"Extract failed: {e}")
                return redirect('upload')

            # Handle multi-sheet Excel or single CSV/JSON
            if isinstance(result, dict):
                # Multi-sheet Excel file
                messages.info(request, f"Detected {len(result)} sheets: {list(result.keys())}")
                all_results = []
                
                for sheet_name, df in result.items():
                    try:
                        # Route to appropriate validator based on sheet name
                        sheet_lower = sheet_name.lower()
                        
                        if 'user' in sheet_lower:
                            clean_df, rejected_df, report = validate_user_sheet(df)
                            if len(clean_df) > 0 or len(rejected_df) > 0:
                                try:
                                    load_result = load_user_sheet(clean_df, rejected_df, f.name, source)
                                    all_results.append(load_result)
                                    messages.success(request, f"[User] {load_result['loaded_rows']} loaded, {load_result['rejected_rows']} rejected")
                                except Exception as e:
                                    messages.error(request, f"[User] Load failed: {e}")
                        
                        elif 'farmer' in sheet_lower:
                            clean_df, rejected_df, report = validate_farmer_sheet(df)
                            if len(clean_df) > 0 or len(rejected_df) > 0:
                                try:
                                    load_result = load_farmer_sheet(clean_df, rejected_df, f.name, source)
                                    all_results.append(load_result)
                                    messages.success(request, f"[Farmer] {load_result['loaded_rows']} loaded, {load_result['rejected_rows']} rejected")
                                except Exception as e:
                                    messages.error(request, f"[Farmer] Load failed: {e}")
                        
                        elif 'payment' in sheet_lower:
                            clean_df, rejected_df, report = validate_payment_sheet(df)
                            if len(clean_df) > 0 or len(rejected_df) > 0:
                                try:
                                    load_result = load_payment_sheet(clean_df, rejected_df, f.name, source)
                                    all_results.append(load_result)
                                    messages.success(request, f"[Payment] {load_result['loaded_rows']} loaded, {load_result['rejected_rows']} rejected")
                                except Exception as e:
                                    messages.error(request, f"[Payment] Load failed: {e}")
                        
                        elif 'delivery' in sheet_lower:
                            clean_df, rejected_df, report = validate_and_clean(df)
                            if len(clean_df) > 0 or len(rejected_df) > 0:
                                try:
                                    load_result = load_all(clean_df, rejected_df, f.name, source)
                                    all_results.append(load_result)
                                    messages.success(request, f"[Delivery] {load_result['loaded_rows']} loaded, {load_result['rejected_rows']} rejected")
                                except Exception as e:
                                    messages.error(request, f"[Delivery] Load failed: {e}")
                        
                        else:
                            messages.warning(request, f"Sheet '{sheet_name}' not recognized (expected User/Farmer/Payment/Delivery)")
                    
                    except Exception as e:
                        messages.error(request, f"[{sheet_name}] Processing failed: {e}")
                
                if all_results:
                    total_loaded = sum(r['loaded_rows'] for r in all_results)
                    total_rejected = sum(r['rejected_rows'] for r in all_results)
                    messages.info(request, f"Total: {total_loaded} loaded, {total_rejected} rejected across {len(all_results)} sheets")
                
                return redirect('upload')
            
            else:
                # Single CSV/JSON file — assume it's delivery data
                try:
                    cols = list(result.columns)
                    messages.info(request, f"Detected columns: {cols}")
                    if len(result) > 0:
                        first_row = result.iloc[0].to_dict()
                        messages.info(request, f"First row sample: {first_row}")
                except Exception:
                    pass
                
                clean_df, rejected_df, report = validate_and_clean(result)
                
                # Surface validation summary and a few rejection reasons to help debug
                try:
                    if report.get('rejected_rows', 0) > 0:
                        sample_items = []
                        for _, r in rejected_df.head(5).iterrows():
                            reason = r.get('error_reason') if 'error_reason' in r else 'rejected'
                            sample_items.append(f"<li>{reason}</li>")
                        messages.warning(request, f"Validation: {report.get('clean_rows',0)} clean, {report.get('rejected_rows',0)} rejected out of {report.get('total_rows',0)}.")
                        messages.info(request, f"Sample rejections:<ul>{''.join(sample_items)}</ul>")
                    else:
                        messages.info(request, f"Validation: all {report.get('total_rows',0)} rows appear clean.")
                except Exception:
                    pass

                try:
                    result = load_all(clean_df, rejected_df, f.name, source)
                except Exception as e:
                    messages.error(request, f"ETL failed: {e}")
                    return redirect('upload')

                # Messages summarizing results
                messages.success(request, f"Upload complete: {result['loaded_rows']} loaded, {result['rejected_rows']} rejected (out of {result['total_rows']}).")
                if result.get('rejected_file'):
                    media_url = getattr(settings, 'MEDIA_URL', '/media/')
                    file_url = media_url + result['rejected_file']
                    messages.info(request, f"Rejected rows saved: <a href='{file_url}' target='_blank'>Download errors</a>")
                return redirect('upload')
    else:
        form = UploadFileForm()
    return render(request, 'upload.html', {'form': form})
def dashboard_view(request):
    # Simple counts
    from .models import Farmer, Delivery, Payment
    total_farmers = Farmer.objects.count()
    total_deliveries = Delivery.objects.count()
    total_amount = Delivery.objects.aggregate(models.Sum('amount'))['amount__sum'] or 0
    return render(request, 'dashboard.html', {
        'total_farmers': total_farmers,
        'total_deliveries': total_deliveries,
        'total_amount': total_amount
    })