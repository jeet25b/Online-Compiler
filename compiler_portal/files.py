import hashlib
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from workbench.views import current_oracle_session, json_error, read_json, safe_sql_filename, same_origin, MAX_BODY
from .models import SavedSqlFile

def database_identity(request):
    if not request.user.is_authenticated:
        return None
    session = current_oracle_session(request)
    if not session:
        return None
    data = session['settings']
    identity = hashlib.sha256(('\0'.join((data['connectString'].strip().upper(), data['user'].strip().upper()))).encode()).hexdigest()
    return identity

@csrf_exempt
@require_http_methods(['GET','POST'])
def sql_files(request):
    if not same_origin(request): return json_error('Cross-origin API requests are blocked.',403)
    identity = database_identity(request)
    rows = SavedSqlFile.objects.filter(owner=request.user, database_identity=identity) if identity else None
    if rows is None: return json_error('Connect to Oracle first.',401)
    if request.method == 'GET':
        return JsonResponse({'files':sorted(rows.values_list('name',flat=True),key=str.casefold)})
    try:
        payload = read_json(request)
        sql = payload.get('sql')
        if not isinstance(sql,str): return json_error('SQL text is required.')
        if len(sql.encode()) > MAX_BODY: return json_error('File is too large.',413)
        name = safe_sql_filename(payload.get('fileName'))
        SavedSqlFile.objects.update_or_create(owner=request.user, database_identity=identity, name=name, defaults={'sql':sql})
        return JsonResponse({'fileName':name})
    except (ValueError,TypeError,AttributeError) as exc:
        return json_error(str(exc))

@require_http_methods(['GET'])
def sql_file(request,name):
    if not same_origin(request): return json_error('Cross-origin API requests are blocked.',403)
    identity = database_identity(request)
    rows = SavedSqlFile.objects.filter(owner=request.user, database_identity=identity) if identity else None
    if rows is None: return json_error('Connect to Oracle first.',401)
    try:
        row = rows.get(name=safe_sql_filename(name))
    except (SavedSqlFile.DoesNotExist,ValueError,TypeError):
        return json_error('Saved SQL file not found.',404)
    return JsonResponse({'fileName':row.name,'sql':row.sql})
