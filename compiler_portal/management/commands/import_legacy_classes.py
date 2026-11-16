import json
from pathlib import Path
from collections import Counter
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers import serialize
from django.db import connections,transaction
from django.utils import timezone
from workbench.models import PortalUser,Course,Subject,ClassSection,ClassSubject,CompilerLab,TeacherAssignment,Enrollment,LabEnrollment,_portal_secret_cipher

MODELS=[Course,Subject,ClassSection,ClassSubject,CompilerLab,TeacherAssignment,Enrollment,LabEnrollment]
class Command(BaseCommand):
    help='Migrate class structure and memberships from the legacy project. Read-only unless --apply.'
    def add_arguments(self,parser):
        parser.add_argument('--source',required=True)
        parser.add_argument('--apply',action='store_true')
    def handle(self,*args,**options):
        env={}
        for line in (Path(options['source'])/'.env').read_text(encoding='utf-8').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                k,v=line.split('=',1);env[k.strip()]=v.strip().strip('"'+chr(39))
        config=connections['default'].settings_dict.copy()
        config.update(ENGINE='django.db.backends.oracle',NAME=env['LMS_ORACLE_DSN'],USER=env['LMS_ORACLE_USER'],PASSWORD=env['LMS_ORACLE_PASSWORD'],HOST='',PORT='',OPTIONS={},CONN_MAX_AGE=0)
        connections.databases['legacy_classes']=config
        source_users=list(PortalUser.objects.using('legacy_classes').all())
        user_map={}
        for user in source_users:
            matches=list(PortalUser.objects.filter(username__iexact=user.username)[:2])
            if len(matches)==1:user_map[user.pk]=matches[0].pk
        data={model:list(model.objects.using('legacy_classes').all()) for model in MODELS}
        skipped=[]
        for model,rows in data.items():
            for row in rows:
                for field in model._meta.concrete_fields:
                    if field.is_relation and field.related_model==PortalUser and getattr(row,field.attname) not in user_map:
                        skipped.append((model.__name__,row.pk,field.name))
            self.stdout.write(f'{model.__name__}: source={len(rows)}, destination={model.objects.count()}')
        self.stdout.write(f'Unmapped-user references to skip: {len(skipped)}')
        if not options['apply']:return
        stamp=timezone.now().strftime('%Y%m%dT%H%M%S%f')
        folder=Path(settings.BASE_DIR)/'runtime'/'migration-backups';folder.mkdir(parents=True,exist_ok=True)
        maps={PortalUser:user_map};counts={};skipped_rows=[]
        with transaction.atomic():
            objects=[obj for model in MODELS for obj in model.objects.all()]
            snapshot=serialize('json',objects)
            backup=folder/f'classes-before-{stamp}.fernet'
            with backup.open('xb') as f:f.write(_portal_secret_cipher().encrypt(snapshot.encode()))
            for model in MODELS:
                maps[model]={};created=0;reused=0
                unique=list(model._meta.unique_together)
                natural=['code'] if model in [Course,Subject] else list(unique[0])
                for old in data[model]:
                    values={field.attname:getattr(old,field.attname) for field in model._meta.concrete_fields if not field.primary_key}
                    missing=False
                    for field in model._meta.concrete_fields:
                        if field.is_relation:
                            value=values[field.attname]
                            if value is None:continue
                            target=maps.get(field.related_model,{}).get(value)
                            if target is None:missing=True;break
                            values[field.attname]=target
                    if missing:
                        skipped_rows.append({'model':model.__name__,'source_id':old.pk});continue
                    lookup={model._meta.get_field(name).attname:values[model._meta.get_field(name).attname] for name in natural}
                    matches=list(model.objects.filter(**lookup)[:2])
                    if len(matches)>1:raise CommandError('Ambiguous destination class record. Transaction rolled back.')
                    if matches:
                        obj=matches[0];reused+=1
                    else:
                        obj=model.objects.create(**values);created+=1
                    maps[model][old.pk]=obj.pk
                    for field_name,value in lookup.items():
                        if getattr(obj,field_name)!=value:raise CommandError('Class mapping verification failed.')
                counts[model.__name__]={'created':created,'reused':reused,'mapped':len(maps[model])}
            for model in MODELS:
                if model.objects.filter(pk__in=maps[model].values()).count()!=len(set(maps[model].values())):raise CommandError('Persisted class count verification failed.')
            report={'counts':counts,'skipped':skipped_rows,'source_unchanged':True,'backup':str(backup)}
            report_path=folder/f'class-import-{stamp}.json';report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')
        self.stdout.write(json.dumps(counts))
        self.stdout.write(f'Skipped records with missing account dependencies: {len(skipped_rows)}. Report: {report_path}')
