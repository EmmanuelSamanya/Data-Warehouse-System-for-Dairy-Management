import pandas as pd
from io import BytesIO
import json

def extract_file(uploaded_file):
    """Read uploaded file into a DataFrame or dict of DataFrames.

    - CSV/JSON: returns single DataFrame
    - Excel: returns dict {sheet_name: DataFrame} for all sheets
    """
    name = uploaded_file.name
    ext = name.split('.')[-1].lower()
    content = uploaded_file.read()
    if ext == 'csv':
        # Prefer utf-8-sig which strips BOM if present, and use python engine
        # with sep=None to attempt delimiter sniffing for varied CSV sources.
        try:
            df = pd.read_csv(BytesIO(content), encoding='utf-8-sig', sep=None, engine='python')
        except Exception:
            # fallback to latin1 if encoding detection fails
            df = pd.read_csv(BytesIO(content), encoding='latin1', sep=None, engine='python')
        return df
    elif ext in ('xls', 'xlsx'):
        # Read all sheets into a dict
        xl_file = pd.ExcelFile(BytesIO(content), engine='openpyxl')
        sheets_dict = {}
        for sheet_name in xl_file.sheet_names:
            sheets_dict[sheet_name] = pd.read_excel(BytesIO(content), sheet_name=sheet_name, engine='openpyxl')
        return sheets_dict
    elif ext == 'json':
        # Try to interpret JSON intelligently:
        # - If top-level is an object/dict where each key is a sheet name
        #   and the value is an array of records, return a dict of DataFrames
        # - If top-level is an array, return a single DataFrame
        text = content.decode('utf-8')
        try:
            parsed = json.loads(text)
        except Exception:
            # Fallback to pandas which may handle some variants
            try:
                return pd.read_json(BytesIO(content))
            except Exception as e:
                raise ValueError(f'Invalid JSON file: {e}')

        if isinstance(parsed, dict):
            sheets = {}
            for k, v in parsed.items():
                try:
                    # Normalize records into a flat table
                    sheets[k] = pd.json_normalize(v)
                except Exception:
                    # Last resort: coerce via DataFrame
                    sheets[k] = pd.DataFrame(v)
            return sheets
        else:
            # parsed is a list or scalar -> let pandas convert
            try:
                return pd.json_normalize(parsed) if isinstance(parsed, list) else pd.read_json(BytesIO(content))
            except Exception:
                # Try pandas.read_json with lines=True for NDJSON
                try:
                    return pd.read_json(BytesIO(content), lines=True)
                except Exception as e:
                    raise ValueError(f'Unable to parse JSON: {e}')
    else:
        raise ValueError('Unsupported file type')

