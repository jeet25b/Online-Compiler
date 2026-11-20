"""Run with python -m unittest discover -s tests -p test_project_trigger_boundaries.py."""
import ast
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tested_sql_lexer", ROOT / "workbench/sql_lexer.py")
lexer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lexer)
namespace = {"re": re, "split_statements": lexer.split_statements, "tokens": lexer.tokens,
             "validate_project_command": lambda sql: None}

def load_definitions(filename, functions, constants):
    tree = ast.parse((ROOT / "workbench" / filename).read_text(encoding="utf-8"))
    selected = [node for node in tree.body
                if isinstance(node, ast.FunctionDef) and node.name in functions
                or isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in constants for t in node.targets)]
    exec(compile(ast.Module(body=selected, type_ignores=[]), filename, "exec"), namespace)

load_definitions("project_sqlplus.py", set(), {"COMMAND_NAMES", "CLIENT_COMMAND"})
namespace["PROJECT_CLIENT_COMMAND"] = namespace["CLIENT_COMMAND"]
load_definitions("project_runner.py", {"project_file_content", "strip_project_citations"},
                 {"_TRAILING_CITATION", "_PROJECT_SQL_STARTS"})
parse_file = namespace["project_file_content"]
TRIGGER = """CREATE OR REPLACE TRIGGER TRG_PREVENT_SALARY_DECREASE
BEFORE UPDATE OF SALARY
ON EMPLOYEE
FOR EACH ROW
BEGIN
  IF :NEW.SALARY < :OLD.SALARY THEN
    RAISE_APPLICATION_ERROR(-20001, 'Salary cannot be decreased!');
  END IF;
END;"""

class ProjectTriggerBoundaryTests(unittest.TestCase):
    def test_prose_before_trigger_does_not_split_internal_semicolons(self):
        for newline in ("\n", "\r\n"):
            for heading in ("43. Salary trigger", "Prevent salary decrease", "### Salary trigger", "I."):
                with self.subTest(newline=newline, heading=heading):
                    source = (heading + "\n" + TRIGGER + "\n/\nSELECT 1 FROM dual;").replace("\n", newline)
                    parts, ignored = parse_file(source)
                    self.assertEqual(len(parts), 2)
                    self.assertIn("END IF;", parts[0])
                    self.assertTrue(parts[0].endswith("END;"))
                    self.assertEqual(parts[1], "SELECT 1 FROM dual;")
                    self.assertIn(heading, ignored)
                    self.assertNotIn("END IF;", ignored)
                    self.assertNotIn("END;", ignored)

    def test_mixed_script_and_comments_remain_in_order(self):
        source = "CREATE TABLE demo(id NUMBER);\n-- note\n43. Salary trigger\n" + TRIGGER + "\n/\nSELECT ';' FROM dual;"
        parts, ignored = parse_file(source)
        self.assertEqual(len(parts), 3)
        self.assertTrue(parts[1].startswith("CREATE OR REPLACE TRIGGER"))
        self.assertIn("END IF;", parts[1])
        self.assertEqual(ignored, ["43. Salary trigger"])

    def test_internal_sql_and_control_flow_are_not_treated_as_prose_boundaries(self):
        sql = "CREATE TRIGGER t BEFORE UPDATE ON employee BEGIN\nUPDATE demo SET id=2;\nIF 1=1 THEN\nNULL;\nEND IF;\nEND;\n/"
        parts, ignored = parse_file("Trigger example\n" + sql)
        self.assertEqual(len(parts), 1)
        self.assertIn("UPDATE demo SET id=2;", parts[0])
        self.assertIn("END IF;", parts[0])

    def test_multiline_sql_is_not_split_at_its_select_subquery(self):
        sql = "INSERT INTO demo\nSELECT 1 FROM dual;\nSELECT 2 FROM dual;"
        parts, ignored = parse_file(sql)
        self.assertEqual(len(parts), 2)
        self.assertTrue(parts[0].startswith("INSERT INTO demo\nSELECT"))
        self.assertEqual(ignored, [])

    def test_missing_slash_is_reported_for_the_trigger_not_its_heading(self):
        missing = []
        parts, _ = parse_file("43. Salary trigger\n" + TRIGGER, missing_slashes=missing)
        self.assertEqual(len(parts), 1)
        self.assertEqual(missing, [0])

if __name__ == "__main__":
    unittest.main()
