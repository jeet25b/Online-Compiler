/* Pinned local CPython/Pyodide runtime; never executes on the host. */
'use strict';
importScripts('/portal/vendor/pyodide/pyodide.js');
let runtime;
self.onmessage=async({data})=>{
 try {
  postMessage({type:'status',text:'Loading Python…'});
  let total=0;
  function output(chunk){total+=chunk.length;if(total>200000)throw Error('Output limit reached (200 KB).');postMessage({type:'output',text:chunk});}
  const stdlib=await fetch('/portal/vendor/pyodide/python_stdlib.zip',{method:'HEAD'});
  if(!stdlib.ok)throw Error('Python standard library could not load (HTTP '+stdlib.status+'). The deployment must include python_stdlib.zip.');
  runtime=await loadPyodide({indexURL:'/portal/vendor/pyodide/',stdout:text=>output(text+'\n'),stderr:text=>output(text+'\n')});
  const control=new Int32Array(data.input,0,4),bytes=new Uint8Array(data.input,16),decoder=new TextDecoder();
  runtime.setStdin({stdin(){
   postMessage({type:'input'});
   while(Atomics.load(control,0)===0){Atomics.wait(control,0,0,100);runtime.checkInterrupt();}
   const state=Atomics.load(control,0);
   if(state===2)return null;
   const text=decoder.decode(bytes.slice(0,Atomics.load(control,1)));
   Atomics.store(control,0,0);postMessage({type:'consumed'});return text;
  },isatty:true});
  const decoderOut=new TextDecoder();
  runtime.setStdout({write(buffer){output(decoderOut.decode(buffer,{stream:true}));return buffer.length;},isatty:true});
  runtime.setStderr({write(buffer){output(new TextDecoder().decode(buffer));return buffer.length;},isatty:true});
  postMessage({type:'status',text:'Running Python'});
  runtime.FS.writeFile('/home/pyodide/main.py',data.source);
  runtime.runPython("import runpy\nrunpy.run_path('/home/pyodide/main.py', run_name='__main__')");
  postMessage({type:'done',ok:true});
 } catch(error){postMessage({type:'output',text:'\n'+String(error.message||error)+'\n'});postMessage({type:'done',ok:false});}
};
