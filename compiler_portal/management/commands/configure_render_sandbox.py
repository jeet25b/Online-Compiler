"""Explicit operator setup/probe commands. No API secrets are printed."""
import os
from django.core.management.base import BaseCommand, CommandError
from compiler_portal.render_sandbox import configuration, capabilities, RenderProvider, validate_program


class Command(BaseCommand):
    help='Check Render compiler configuration, create a group, import its image, or explicitly run a billed cloud probe.'

    def add_arguments(self, parser):
        actions=parser.add_mutually_exclusive_group()
        actions.add_argument('--create-group',metavar='NAME')
        actions.add_argument('--import-image',metavar='REGISTRY_IMAGE')
        actions.add_argument('--live',action='store_true',help='Create one billed temporary sandbox and verify C/C++/Python plus terminal input.')
        parser.add_argument('--image-name',default='compiler-runner')

    def handle(self, *args, **options):
        config=configuration()
        required=['RENDER_API_KEY','RENDER_WORKSPACE_ID'] if options['create_group'] else ['RENDER_API_KEY','RENDER_WORKSPACE_ID','RENDER_SANDBOX_GROUP_ID'] if options['import_image'] else list(config)
        missing=[name for name in required if not config[name]]
        if missing: raise CommandError('Set these server environment variables: '+', '.join(missing))
        if options['create_group'] or options['import_image']:
            from render import Render
            client=Render(token=config['RENDER_API_KEY'],owner_id=config['RENDER_WORKSPACE_ID'])
            if options['create_group']:
                group=client.sandboxes.create_group(options['create_group'])
                self.stdout.write('Set RENDER_SANDBOX_GROUP_ID='+group.id)
            else:
                image=client.sandboxes.images.import_(sandbox_group_id=config['RENDER_SANDBOX_GROUP_ID'],name=options['image_name'],source=options['import_image'])
                self.stdout.write('Waiting for the runner image import…')
                client.sandboxes.images.wait_until_ready(sandbox_group_id=config['RENDER_SANDBOX_GROUP_ID'],image_id=image.id)
                self.stdout.write('Set RENDER_SANDBOX_IMAGE='+image.id)
            return
        if not options['live']:
            self.stdout.write(self.style.SUCCESS(capabilities()['message']+' No sandbox was created. Use --live for an explicit billed probe.'))
            return
        source='''import subprocess
from pathlib import Path
Path('check.c').write_text('#include <stdio.h>\\nint main(void){puts("C_READY");return 0;}')
Path('check.cpp').write_text('#include <iostream>\\nint main(){std::cout<<"CPP_READY\\\\n";}')
for compiler,file,target in [('gcc','check.c','check-c'),('g++','check.cpp','check-cpp')]:
    subprocess.run([compiler,file,'-o',target],check=True)
    subprocess.run(['./'+target],check=True)
print('PYTHON_READY',flush=True)
value=input('Value: ')
assert value=='21',repr(value)
print('INPUT_READY',flush=True)
'''
        provider=RenderProvider();sandbox_id=None;output='';replied=False;verdict=None
        try:
            sandbox_id=provider.create('operator-probe')
            provider.prepare(sandbox_id,validate_program({'language':'PYTHON','source':source}))
            for event in provider.events(sandbox_id):
                if event['type']=='output':
                    output+=event['text'];self.stdout.write(event['text'],ending='')
                    if 'Value: ' in output and not replied:
                        replied=True;provider.input(sandbox_id,'input','21\n')
                elif event['type']=='done':verdict=event
            if not verdict or verdict.get('status')!='success' or not all(marker in output for marker in ['C_READY','CPP_READY','PYTHON_READY','INPUT_READY']):
                raise CommandError('Cloud compiler probe did not pass. Verify the imported image and sandbox account access.')
            self.stdout.write(self.style.SUCCESS('\nRender C/C++/Python and live terminal input verified.'))
        finally:
            if sandbox_id:provider.terminate(sandbox_id)
