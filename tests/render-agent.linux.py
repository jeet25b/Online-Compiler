"""Exercise the exact remote supervisor in an isolated Linux temporary directory."""
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
import time

agent_source=Path(sys.argv[1]).read_text()

def check(source, *, action=None, expected='', status='success', seconds=4, language='PYTHON', extra_files=None):
    with tempfile.TemporaryDirectory(prefix='codex-render-agent-') as directory:
        root=Path(directory);os.chmod(root,0o755)
        agent=agent_source.replace('/tmp/student-workspace',str(root/'work')).replace('/tmp/compiler-request.json',str(root/'request.json')).replace('/tmp/compiler-input.sock',str(root/'input.sock')).replace('/usr/local/bin/python3',sys.executable)
        (root/'agent.py').write_text(agent)
        entry='main.py' if language=='PYTHON' else 'main.c' if language=='C' else 'main.cpp'
        files=[{'path':entry,'contents':source}]+(extra_files or [])
        request={'language':language,'files':files,'entry':entry,'run_seconds':seconds,'compiler':'gcc' if language=='C' else 'g++','flags':['-std=c17' if language=='C' else '-std=c++20','-Wall','-O0'],'sources':[file['path'] for file in files if file['path'].endswith(('.c','.cpp'))]}
        (root/'request.json').write_text(json.dumps(request))
        process=subprocess.Popen([sys.executable,str(root/'agent.py')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        pending=b'';events=[];output='';sent=False;deadline=time.monotonic()+15
        try:
            while time.monotonic()<deadline:
                ready,_,_=select.select([process.stdout],[],[],.1)
                if not ready:
                    if process.poll() is not None:break
                    continue
                chunk=os.read(process.stdout.fileno(),65536)
                if not chunk:break
                pending+=chunk
                while b'\n' in pending:
                    row,pending=pending.split(b'\n',1)
                    event=json.loads(row);events.append(event)
                    if event['type']=='output': output+=event['text']
                if action and not sent and 'Value: ' in output:
                    client=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);client.connect(str(root/'input.sock'))
                    client.sendall(json.dumps(action).encode());client.close();sent=True
            process.wait(timeout=3)
            assert process.returncode==0,(events,process.stderr.read().decode())
            final=next(event for event in events if event['type']=='done')
            assert final['status']==status,(final,output)
            assert expected in output,(expected,output)
            return output,final
        finally:
            if process.poll() is None:process.kill();process.wait()

output,_=check('import os\nprint("uid",os.geteuid())\nprint("NNP",next(line.split()[1] for line in open("/proc/self/status") if line.startswith("NoNewPrivs:")))\nname=input("Value: ")\nprint("Hello",name)',action={'action':'input','text':'Asha\n'},expected='Hello Asha')
assert 'uid 65534' in output
assert 'NNP 1' in output
check('try:\n input("Value: ")\nexcept EOFError:\n print("EOF received")',action={'action':'eof'},expected='EOF received')
check('raise ValueError("student diagnostic")',expected='student diagnostic',status='runtime_error')
_,final=check('while True:\n pass',status='runtime_error',seconds=1)
assert 'Time limit' in final['reason'],final
print('PASS real Linux supervisor: unprivileged Python, inline PTY input, EOF, runtime errors and time-limit process cleanup.')

check('#include <stdio.h>\nint main(void){int n;printf("Value: ");if(scanf("%d",&n)!=1)return 1;printf("C result: %d\\n",n*2);return 0;}',language='C',action={'action':'input','text':'21\n'},expected='C result: 42')
check('#include <iostream>\nint main(){int n;std::cout<<"Value: ";std::cin>>n;std::cout<<"C++ result: "<<n*2<<"\\n";}',language='CPP',action={'action':'input','text':'21\n'},expected='C++ result: 42')
check('int main( {',language='C',expected='error:',status='compile_error')
check('#include <stdio.h>\n#include "helper.h"\nint main(void){printf("multi: %d\\n",twice(21));return 0;}',language='C',extra_files=[{'path':'helper.h','contents':'int twice(int n);'},{'path':'helper.c','contents':'int twice(int n){return n*2;}'}],expected='multi: 42')
print('PASS real GCC/G++ supervisor: inline scanf/cin input, compilation diagnostics and multi-file C programs.')

# Also validate the source used by the operator's real Render --live probe.
import ast
command=Path(sys.argv[1]).parents[1]/'management'/'commands'/'configure_render_sandbox.py'
node=ast.parse(command.read_text())
probe=next(ast.literal_eval(item.value) for item in ast.walk(node) if isinstance(item,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='source' for target in item.targets))
check(probe,action={'action':'input','text':'21\n'},expected='INPUT_READY',seconds=15)
print('PASS operator live-probe program source: GCC, G++, Python and PTY input markers.')
