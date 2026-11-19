const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('templates/teacher-project-runner.html','utf8');
const start=template.indexOf('function projectRunCanRestart(');
const source=template.slice(start,template.indexOf('\n',start));
const context={projectRunNeedsRestart:run=>!!run.lostSession};vm.createContext(context);vm.runInContext(source,context);
const run=(status,extra={})=>({status,nextIndex:1,statements:['SELECT 1;','SELECT 2;'],...extra});
test('restart is shown only for stopped sandboxes with statements remaining',()=>{
 assert.equal(context.projectRunCanRestart(run('cancelled')),true);
 assert.equal(context.projectRunCanRestart(run('paused',{sandboxActive:false})),true);
 assert.equal(context.projectRunCanRestart(run('paused',{lostSession:true})),true);
 for(const status of ['completed','running','queued','pending'])assert.equal(context.projectRunCanRestart(run(status,{sandboxActive:false})),false);
 assert.equal(context.projectRunCanRestart(run('paused',{sandboxActive:true})),false);
});
test('fully processed files never offer restart, even when cancelled or expired',()=>{
 for(const status of ['completed','cancelled','paused'])assert.equal(context.projectRunCanRestart(run(status,{nextIndex:2,sandboxActive:false,lostSession:true})),false);
 assert.equal(context.projectRunCanRestart(run('cancelled',{nextIndex:0,statements:[]})),false);
});
