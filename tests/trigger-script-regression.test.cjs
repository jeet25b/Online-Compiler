const test=require('node:test'),assert=require('node:assert/strict');
const core=require('../online-oracle-compiler/workspace-core.js');
const trigger=`CREATE OR REPLACE TRIGGER TRG_PREVENT_SALARY_DECREASE
BEFORE UPDATE OF SALARY
ON EMPLOYEE
FOR EACH ROW
BEGIN
  IF :NEW.SALARY < :OLD.SALARY THEN
    RAISE_APPLICATION_ERROR(
      -20001,
      'Salary cannot be decreased!'
    );
  END IF;
END;`;
test('salary trigger is one executable statement and row records are not binds',()=>{
 const statements=core.ranges(trigger+'\n/\nSELECT 1 FROM dual;');
 assert.equal(statements.length,2);assert.equal(statements[0].sql,trigger);assert.deepEqual(core.binds(trigger),[]);
 for(const word of ['RAISE_APPLICATION_ERROR','END IF;','END;'])assert(statements[0].sql.includes(word));
});
test('SQLcl transcript cleaning keeps trigger closing statements after its internal semicolons',()=>{
 const numbered=trigger.split('\n').map((line,i)=>i===0?'SQL> '+line:String(i+1).padStart(3)+'  '+line).join('\n');
 for(const source of [numbered+'\nSQL> /\nTrigger created.\nSQL> SELECT 1 FROM dual;',
   'SQL> '+trigger+'\n/\nTrigger created.\nSQL> SELECT 1 FROM dual;']){
  const cleaned=core.stripSqlPlusPrompts(core.cleanSqlPlusTranscript(source));
  assert(cleaned.includes('END IF;'));assert(cleaned.includes('END;'));assert(!cleaned.includes('Trigger created.'));
  const parts=core.ranges(cleaned);assert.equal(parts.length,2);assert(parts[0].sql.includes('END IF;'));assert(parts[1].sql.startsWith('SELECT'));
 }
});
test('anonymous blocks retain every semicolon while SELECT output is still cleaned',()=>{
 const source='SQL> BEGIN\n  DBMS_OUTPUT.PUT_LINE(\'hello; world\');\n  NULL;\nEND;\n/\nhello; world\nPL/SQL procedure successfully completed.\nSQL> SELECT 1 FROM dual;\n1\n1 row selected.';
 const cleaned=core.stripSqlPlusPrompts(core.cleanSqlPlusTranscript(source));
 assert(cleaned.includes('NULL;'));assert(cleaned.includes('END;'));assert(!cleaned.includes('1 row selected.'));
 assert.equal(core.ranges(cleaned).length,2);
});
test('ordinary query transcripts still discard result rows',()=>{
 const cleaned=core.stripSqlPlusPrompts(core.cleanSqlPlusTranscript('SQL> SELECT 1 FROM dual;\n1\n1 row selected.\nSQL> SELECT 2 FROM dual;'));
 assert.equal(core.ranges(cleaned).length,2);assert(!cleaned.includes('row selected'));
});

 test('Run statement selects the entire trigger inside a mixed script',()=>{
  const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
  const source=fs.readFileSync(path.join(__dirname,'../app.js'),'utf8');
  const begin=source.indexOf('function selectStatementRange()'),end=source.indexOf('async function getOnlineDescribe',begin);
  const sql='SELECT 1 FROM dual;\n'+trigger+'\n/\nSELECT 2 FROM dual;';
  const cursor=sql.indexOf('RAISE_APPLICATION_ERROR');
  const ctx={window:{CompilerWorkspace:core},editor:{value:sql,selectionStart:cursor,selectionEnd:cursor}};
  vm.runInNewContext(source.slice(begin,end),ctx);
  assert.equal(ctx.selectStatementRange().sql,trigger);
 });
