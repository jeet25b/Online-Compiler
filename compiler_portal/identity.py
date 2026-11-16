import re
from workbench.models import normalize_mobile_number


def account_id(user):
    # The database primary key is unique and stable across username/email changes.
    prefix = 'A' if user.is_superuser or user.role == 'ADMIN' else 'T' if user.role == 'TEACHER' else 'S'
    return f'{prefix}{user.pk:08d}'


def account_pk(value):
    match = re.fullmatch(r'(?:OC-|[STA])([0-9]{8,19})', value, re.IGNORECASE)
    if not match:
        return None
    number = int(match.group(1))
    return number if 0 < number <= 9223372036854775807 else None
