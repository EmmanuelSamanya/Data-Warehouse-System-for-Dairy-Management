import pandas as pd
import re
from typing import Tuple

VALID_QUALITIES = {'A', 'B', 'C'}

def normalize_colnames(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    new_cols = []
    for c in df.columns:
        s = str(c)
        # strip common BOM / invisible markers and normalize
        s = s.replace('\ufeff', '').replace('\ufffe', '').strip()
        s = s.lower().strip().replace(' ', '_')
        new_cols.append(s)
    df.columns = new_cols
    return df

def normalize_name(name: str) -> str:
    if not name or pd.isna(name):
        return None
    s = str(name).strip()
    return " ".join([p.capitalize() for p in s.split()])

def normalize_phone(phone: str) -> str:
    if phone is None or (isinstance(phone, float) and pd.isna(phone)):
        return None
    s = re.sub(r'\D', '', str(phone))
    if s.startswith('0') and len(s) >= 9:
        # assuming local like 07xxxxxxxx -> +2567xxxxxxxx or 256...
        # We'll keep as digits and mark invalid if short
        s = s  # keep numeric string
    # basic length check
    if len(s) < 7:  # too short to be valid
        return None
    return s

def safe_date_parse(value):
    # returns python date or None
    try:
        d = pd.to_datetime(value, errors='coerce')
        if pd.isna(d):
            return None
        return d.date()
    except Exception:
        return None

def safe_decimal(value):
    try:
        if value is None:
            return None
        s = str(value).strip()
        neg = False
        if s.startswith('(') and s.endswith(')'):
            neg = True
            s = s[1:-1]
        # remove common thousands separators and currency symbols
        s = re.sub(r'[,$£€\s]', '', s)
        # keep only digits, dot and minus
        s = re.sub(r'[^0-9.\-]', '', s)
        if s in ('', '.'):
            return None
        v = pd.to_numeric(s, errors='coerce')
        if pd.isna(v):
            return None
        if neg:
            v = -v
        return v
    except Exception:
        return None

def validate_and_clean(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, dict]:
    """
    Returns:
      clean_df: rows that passed validation
      rejected_df: rows that failed with column 'error_reason'
      report: dict with counts
    """
    df = normalize_colnames(df)
    df = df.copy()

    # fuzzy mapping of common header variants to expected names
    cols = list(df.columns)
    mapping_rules = {
        'farmer_name': ['farmer', 'farmer_name', 'farmername', 'customer', 'client', 'supplier', 'name'],
        'phone': ['phone', 'phone_number', 'mobile', 'tel', 'contact'],
        'date': ['date', 'delivery_date', 'delivery', 'transaction_date', 'txn_date'],
        'quantity': ['quantity', 'qty', 'litres', 'liters', 'volume'],
        'quality_grade': ['quality', 'quality_grade', 'grade'],
        'amount': ['amount', 'total_amount', 'value', 'paid', 'price'],
        'operator_name': ['operator', 'operator_name', 'collector', 'staff'],
        'operator_email': ['operator_email', 'email', 'collector_email']
    }

    def _find_column(cols, patterns):
        for pat in patterns:
            for c in cols:
                if pat in c:
                    return c
        return None

    rename_map = {}
    for target, patterns in mapping_rules.items():
        found = _find_column(cols, patterns)
        if found:
            rename_map[found] = target
    if rename_map:
        df.rename(columns=rename_map, inplace=True)

    # trim strings
    for col in df.select_dtypes(include=['object']).columns:
        df[col] = df[col].astype(str).str.strip().replace({'nan': None})

    # initialize results
    clean_rows = []
    rejected_rows = []

    # Use a seen set to detect duplicates (farmer_name, date, quantity, operator_email)
    seen = set()

    total = len(df)
    for idx, row in df.iterrows():
        reasons = []
        # Farmer name
        farmer_name = row.get('farmer_name') or None
        farmer_name_norm = normalize_name(farmer_name) if farmer_name else None
        if not farmer_name_norm:
            reasons.append('Missing farmer_name')

        # Date
        date_val = safe_date_parse(row.get('date'))
        if date_val is None:
            reasons.append('Invalid or missing date')

        # Quantity
        quantity = safe_decimal(row.get('quantity'))
        if quantity is None:
            reasons.append('Invalid or missing quantity')
        elif quantity < 0:
            reasons.append('Negative quantity')

        # Amount
        amount = safe_decimal(row.get('amount'))
        if amount is None:
            # Accept missing amount from different sources: default to 0.0
            amount = 0.0
        elif amount < 0:
            reasons.append('Negative amount')

        # Quality grade
        q = row.get('quality_grade') or None
        q_norm = None
        if q:
            q_norm = str(q).strip().upper()
            # accept values like 'A+', 'a - good', 'grade B' by extracting first A/B/C
            m = re.search(r'([ABC])', q_norm)
            if m:
                q_norm = m.group(1)
            if q_norm not in VALID_QUALITIES:
                reasons.append(f'Invalid quality_grade: {q}')
        else:
            reasons.append('Missing quality_grade')

        # Phone normalization (optional, invalid phone won't reject farmer but will be flagged)
        phone_norm = normalize_phone(row.get('phone'))
        if phone_norm is None:
            # treat missing phone as warning, not fatal. Comment out next line if phone must be mandatory.
            # reasons.append('Invalid or missing phone')
            phone_norm = None

        # Operator (try to keep operator info; not mandatory)
        operator_email = row.get('operator_email') or None
        operator_name = row.get('operator_name') or None

        # Duplicate check key (record duplicates but do not reject on that alone)
        dup_key = (farmer_name_norm, date_val, float(quantity) if quantity is not None else None, operator_email)
        if dup_key in seen:
            duplicate = True
        else:
            duplicate = False
            seen.add(dup_key)

        if reasons:
            # build rejected row with reason
            r = row.to_dict()
            r['error_reason'] = '; '.join(reasons)
            rejected_rows.append(r)
        else:
            # build normalized clean row dict
            clean = {
                'farmer_name': farmer_name_norm,
                'phone': phone_norm,
                'date': date_val,
                'quantity': float(quantity),
                'quality_grade': q_norm,
                'amount': float(amount),
                'operator_name': operator_name,
                'operator_email': operator_email
            }
            clean_rows.append(clean)

    clean_df = pd.DataFrame(clean_rows)
    rejected_df = pd.DataFrame(rejected_rows)
    report = {
        'total_rows': total,
        'clean_rows': len(clean_df),
        'rejected_rows': len(rejected_df)
    }
    return clean_df, rejected_df, report


# --- Sheet-specific validators ---

def validate_user_sheet(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Validate User sheet (name, email, role, uid)."""
    df = normalize_colnames(df)
    df = df.copy()
    
    # fuzzy column mapping for User sheet
    cols = list(df.columns)
    mapping_rules = {
        'name': ['name', 'username', 'user_name', 'staff_name'],
        'email': ['email', 'email_address'],
        'role': ['role', 'position', 'designation'],
        'uid': ['uid', 'user_id', 'userid', 'id']
    }
    
    def _find_column(cols, patterns):
        for pat in patterns:
            for c in cols:
                if pat in c:
                    return c
        return None
    
    rename_map = {}
    for target, patterns in mapping_rules.items():
        found = _find_column(cols, patterns)
        if found:
            rename_map[found] = target
    if rename_map:
        df.rename(columns=rename_map, inplace=True)
    
    # trim strings
    for col in df.select_dtypes(include=['object']).columns:
        df[col] = df[col].astype(str).str.strip().replace({'nan': None})
    
    clean_rows = []
    rejected_rows = []
    
    for idx, row in df.iterrows():
        reasons = []
        name = row.get('name') or None
        name_norm = normalize_name(name) if name else None
        if not name_norm:
            reasons.append('Missing name')
        
        email = row.get('email') or None
        if not email or '@' not in str(email):
            reasons.append('Invalid or missing email')
        
        role = row.get('role') or None
        if not role:
            reasons.append('Missing role')
        
        uid = row.get('uid') or None
        if not uid:
            reasons.append('Missing uid')
        
        if reasons:
            r = row.to_dict()
            r['error_reason'] = '; '.join(reasons)
            rejected_rows.append(r)
        else:
            clean = {
                'name': name_norm,
                'email': str(email).strip(),
                'role': str(role).strip(),
                'uid': str(uid).strip()
            }
            clean_rows.append(clean)
    
    clean_df = pd.DataFrame(clean_rows)
    rejected_df = pd.DataFrame(rejected_rows)
    report = {
        'total_rows': len(df),
        'clean_rows': len(clean_df),
        'rejected_rows': len(rejected_df)
    }
    return clean_df, rejected_df, report


def validate_farmer_sheet(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Validate Farmer sheet (name, phone, account_status)."""
    df = normalize_colnames(df)
    df = df.copy()
    
    # fuzzy column mapping for Farmer sheet
    cols = list(df.columns)
    mapping_rules = {
        'name': ['name', 'farmer_name', 'farmername'],
        'phone': ['phone', 'phone_number', 'mobile', 'contact'],
        'account_status': ['account_status', 'status', 'state']
    }
    
    def _find_column(cols, patterns):
        for pat in patterns:
            for c in cols:
                if pat in c:
                    return c
        return None
    
    rename_map = {}
    for target, patterns in mapping_rules.items():
        found = _find_column(cols, patterns)
        if found:
            rename_map[found] = target
    if rename_map:
        df.rename(columns=rename_map, inplace=True)
    
    # trim strings
    for col in df.select_dtypes(include=['object']).columns:
        df[col] = df[col].astype(str).str.strip().replace({'nan': None})
    
    clean_rows = []
    rejected_rows = []
    
    for idx, row in df.iterrows():
        reasons = []
        name = row.get('name') or None
        name_norm = normalize_name(name) if name else None
        if not name_norm:
            reasons.append('Missing name')
        
        phone = row.get('phone')
        phone_norm = normalize_phone(phone) if phone else None
        # phone is optional
        
        status = row.get('account_status') or 'Active'
        
        if reasons:
            r = row.to_dict()
            r['error_reason'] = '; '.join(reasons)
            rejected_rows.append(r)
        else:
            clean = {
                'name': name_norm,
                'phone': phone_norm,
                'account_status': str(status).strip()
            }
            clean_rows.append(clean)
    
    clean_df = pd.DataFrame(clean_rows)
    rejected_df = pd.DataFrame(rejected_rows)
    report = {
        'total_rows': len(df),
        'clean_rows': len(clean_df),
        'rejected_rows': len(rejected_df)
    }
    return clean_df, rejected_df, report


def validate_payment_sheet(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Validate Payment sheet (admin, start_date, end_date, total_amount, status)."""
    df = normalize_colnames(df)
    df = df.copy()
    
    # fuzzy column mapping for Payment sheet
    cols = list(df.columns)
    mapping_rules = {
        'admin': ['admin', 'admin_name', 'officer'],
        'start_date': ['start_date', 'from_date', 'period_start'],
        'end_date': ['end_date', 'to_date', 'period_end'],
        'total_amount': ['total_amount', 'amount', 'value'],
        'status': ['status', 'payment_status']
    }
    
    def _find_column(cols, patterns):
        for pat in patterns:
            for c in cols:
                if pat in c:
                    return c
        return None
    
    rename_map = {}
    for target, patterns in mapping_rules.items():
        found = _find_column(cols, patterns)
        if found:
            rename_map[found] = target
    if rename_map:
        df.rename(columns=rename_map, inplace=True)
    
    # trim strings
    for col in df.select_dtypes(include=['object']).columns:
        df[col] = df[col].astype(str).str.strip().replace({'nan': None})
    
    clean_rows = []
    rejected_rows = []
    
    for idx, row in df.iterrows():
        reasons = []
        admin = row.get('admin') or None
        if not admin:
            reasons.append('Missing admin')
        
        start_date = safe_date_parse(row.get('start_date'))
        if start_date is None:
            # Allow missing dates; use a default
            import datetime
            start_date = datetime.date(2024, 1, 1)
        
        end_date = safe_date_parse(row.get('end_date'))
        if end_date is None:
            # Allow missing dates; use a default
            import datetime
            end_date = datetime.date(2024, 12, 31)
        
        amount = safe_decimal(row.get('total_amount'))
        if amount is None:
            amount = 0.0
        
        status = row.get('status') or 'Pending'
        
        if reasons:
            r = row.to_dict()
            r['error_reason'] = '; '.join(reasons)
            rejected_rows.append(r)
        else:
            clean = {
                'admin': str(admin).strip(),
                'start_date': start_date,
                'end_date': end_date,
                'total_amount': float(amount),
                'status': str(status).strip()
            }
            clean_rows.append(clean)
    
    clean_df = pd.DataFrame(clean_rows)
    rejected_df = pd.DataFrame(rejected_rows)
    report = {
        'total_rows': len(df),
        'clean_rows': len(clean_df),
        'rejected_rows': len(rejected_df)
    }
    return clean_df, rejected_df, report
