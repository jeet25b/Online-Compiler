-- Run only through the isolated Project File Checker.
SET SERVEROUTPUT ON
CREATE TABLE sandbox_items (id NUMBER PRIMARY KEY, label VARCHAR2(80));

CREATE OR REPLACE TRIGGER sandbox_items_label
BEFORE INSERT ON sandbox_items
FOR EACH ROW
BEGIN
  :NEW.label := UPPER(:NEW.label);
END;
/

INSERT INTO sandbox_items VALUES (1, 'first item');
INSERT INTO sandbox_items VALUES (2, 'second item');

DECLARE
  CURSOR item_cursor IS SELECT id, label FROM sandbox_items ORDER BY id;
BEGIN
  FOR item IN item_cursor LOOP
    DBMS_OUTPUT.PUT_LINE(item.id || ': ' || item.label);
  END LOOP;
END;
/

SELECT id, label FROM sandbox_items ORDER BY id;
