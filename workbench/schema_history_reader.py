"""Read history from the connected schema without touching the editor transaction."""
from datetime import date, datetime, time, timedelta
from django.http import JsonResponse
from django.utils import timezone
from .schema_history import _code


def schema_history_response(request):
    from .views import current_oracle_session, open_oracle_connection, connect_options
    if request.method != 'GET':
        return JsonResponse({'error':'Schema history is read-only in the portal.'},status=403)
    session=current_oracle_session(request)
    if not session or not session.get('settings'):
        return JsonResponse({'error':'Connect to your Oracle database to view its SQL history.','records':[]},status=409)
    settings=session['settings']
    clauses=['PORTAL_USER = :portal_user']
    binds={'portal_user':request.user.username}
    source=request.GET.get('source','all')
    status=request.GET.get('status','all')
    if source in ('PL/SQL','SQL*Plus'):
        clauses.append('EXECUTION_SOURCE = :source');binds['source']=source
    if status=='error': clauses.append('1 = 0')
    search=request.GET.get('search','').strip()[:200]
    if search:
        clauses.append('DBMS_LOB.INSTR(LOWER(SQL_TEXT), :search) > 0');binds['search']=search.lower()
    for parameter,operator,days in [('from','>=',0),('to','<',1)]:
        raw=request.GET.get(parameter,'')
        if raw:
            try:
                value=date.fromisoformat(raw)+timedelta(days=days)
                binds[parameter+'_date']=timezone.make_aware(datetime.combine(value,time.min))
            except (ValueError,OverflowError):
                return JsonResponse({'error':f'Invalid {parameter} date.'},status=400)
            clauses.append(f'EXECUTED_AT {operator} :{parameter}_date')
    def integer(name,default,maximum):
        try:return min(maximum,max(1,int(request.GET.get(name,default))))
        except (ValueError,TypeError):return default
    page=integer('page',1,10000000);size=integer('pageSize',100,1000)
    sort={'executedAt':'EXECUTED_AT','source':'EXECUTION_SOURCE','durationMs':'DURATION_MS','rows':'ROW_COUNT','sql':'DBMS_LOB.SUBSTR(SQL_TEXT, 200, 1)'}.get(request.GET.get('sort'),'EXECUTED_AT')
    direction='ASC' if request.GET.get('direction')=='asc' else 'DESC'
    connection=None
    records=[];total=0;successful=0;pages=1
    try:
        connection=open_oracle_connection(connect_options(settings))
        with connection.cursor() as cursor:
            today=timezone.localdate()
            lower=timezone.make_aware(datetime.combine(today,time.min))
            upper=lower+timedelta(days=1)
            cursor.execute('SELECT COUNT(*) FROM PORTAL_SQL_HISTORY WHERE PORTAL_USER = :portal_user AND EXECUTED_AT >= :start_at AND EXECUTED_AT < :end_at',portal_user=request.user.username,start_at=lower,end_at=upper)
            successful=int(cursor.fetchone()[0])
            where=' AND '.join(clauses)
            cursor.execute('SELECT COUNT(*) FROM PORTAL_SQL_HISTORY WHERE '+where,binds)
            total=int(cursor.fetchone()[0]);pages=max(1,(total+size-1)//size);page=min(page,pages)
            query=f'SELECT HISTORY_ID, EXECUTED_AT, EXECUTION_SOURCE, SQL_TEXT, DURATION_MS, ROW_COUNT FROM PORTAL_SQL_HISTORY WHERE {where} ORDER BY {sort} {direction}, HISTORY_ID {direction} OFFSET :offset_rows ROWS FETCH NEXT :limit_rows ROWS ONLY'
            cursor.execute(query,{**binds,'offset_rows':(page-1)*size,'limit_rows':size})
            for identifier,executed,source,sql,duration,rows in cursor:
                text=sql.read() if hasattr(sql,'read') else str(sql or '')
                records.append({'id':int(identifier),'studentId':request.user.pk,'studentName':request.user.get_full_name() or request.user.username,'studentNumber':request.user.student_number,'sql':text,'source':source,'status':'success','durationMs':int(duration or 0),'rows':int(rows or 0),'message':'','isActive':True,'inputMethod':'','inputSourceMap':[],'focusLossCount':0,'executedAt':executed.isoformat()})
    except Exception as error:
        if _code(error)!=942:
            return JsonResponse({'error':'Could not read PORTAL_SQL_HISTORY from the connected schema. Check the connection and table structure.'},status=503)
        # A schema with no history table has no saved executions. Never create a
        # table or commit user work while handling a read-only history request.
    finally:
        if connection is not None:
            connection.close()
    return JsonResponse({'classes':[],'students':[{'id':request.user.pk,'name':request.user.get_full_name() or request.user.username,'number':request.user.student_number,'isActive':request.user.is_active}],'studentScope':'own','todayCounts':{'successful':successful,'failed':0},'records':records,'pagination':{'page':page,'pageSize':size,'total':total,'pages':pages},'historyStorage':'connected-schema','historyTable':'PORTAL_SQL_HISTORY'})
