import json
import os
import shutil
from pathlib import Path
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from workbench import project_runner
from workbench.models import ProjectExecution, ProjectRunnerConfiguration

def can_view_checker_management(user):
    return user.is_superuser or user.has_portal_role('ADMIN') or user.has_portal_role('TEACHER')


def prerequisite():
    try:
        from workbench.project_sqlplus import project_backend
        if project_backend() == 'python':
            import oracledb
            if not oracledb.is_thin_mode():
                return 'The Python sandbox requires python-oracledb Thin mode. Restart without Oracle Client initialization.'
            return ''
        executable = os.environ.get('PROJECT_SQLPLUS_EXECUTABLE') or shutil.which('sqlplus')
        if not executable or not Path(executable).is_file():
            return 'The selected SQL*Plus backend requires SQL*Plus on the execution server. Use PROJECT_EXECUTION_BACKEND=python for client-free checks.'
    except (ImportError, ValueError) as exc:
        return str(exc)
    return ''

@login_required
def page(request):
    configuration=ProjectRunnerConfiguration.objects.select_related('sandbox_connection').filter(pk=1).first()
    latest=next((run for run in ProjectExecution.objects.filter(owner=request.user,activity_kind='file').order_by('-created_at','-pk') if (run.workspace_state or {}).get('reportDeleted') is not True),None)
    initial=project_runner._payload(latest) if latest else None
    if initial:
        initial.update(source=latest.source_text,fileName=latest.original_file_name or latest.name,readOnlyReport=False)
    message = prerequisite()
    return render(request,'teacher-project-runner.html',{
        'sandbox_configuration':configuration,'checker_prerequisite':message,'checker_ready':bool(configuration) and not message,
        'can_configure_sandbox':request.user.is_superuser,'can_manage_teacher_capacity':request.user.is_superuser,
        'can_view_project_reports':can_view_checker_management(request.user),'portal_role':request.user.role,'initial_project_check':initial,
        'assessment':None,'project_shared_files':[],'project_check_students':[],
    })

@login_required
@require_http_methods(['POST'])
def start(request):
    if len(request.body)>300*1024: return JsonResponse({'error':'Project file is too large (maximum 256 KB).'},status=413)
    message=prerequisite()
    if message: return JsonResponse({'error':message},status=503)
    try:
        data=json.loads(request.body)
        if not isinstance(data,dict):raise ValueError
        if len(str(data.get('source','')).encode())>256*1024:raise ValueError
    except (ValueError,TypeError):return JsonResponse({'error':'Upload a SQL/TXT file of at most 256 KB.'},status=400)
    return project_runner.project_start(request)

@login_required
@require_http_methods(['POST'])
def configure(request):
    if not request.user.is_superuser: return JsonResponse({'error':'Only administrators can configure isolated checking.'},status=403)
    initial=not ProjectRunnerConfiguration.objects.filter(pk=1).exists()
    result=project_runner.project_runner_configure(request)
    if initial and result.status_code==200:
        ProjectRunnerConfiguration.objects.filter(pk=1).update(teacher_active_checks=1,student_active_checks=1,max_active_checks=2)
    return result

@login_required
@require_http_methods(['POST'])
def capacity(request):
    if not request.user.is_superuser:return JsonResponse({'error':'Only administrators can change checker capacity.'},status=403)
    try:
        body=json.loads(request.body)
        maximum=int(os.environ.get('COMPILER_CHECKER_CAPACITY','2'))
        if int(body['teacherActiveChecks'])+int(body['studentActiveChecks'])>maximum:
            return JsonResponse({'error':f'This hosting configuration allows at most {maximum} concurrent checks.'},status=400)
    except (ValueError,KeyError,TypeError):return JsonResponse({'error':'Invalid capacity settings.'},status=400)
    return project_runner.project_runner_capacity(request)


@login_required
@require_http_methods(['GET', 'POST', 'DELETE'])
def reports(request):
    if not can_view_checker_management(request.user):
        return JsonResponse({'error':'Only administrators and teachers can access file-checking reports.'},status=403)
    return project_runner.project_reports(request)
