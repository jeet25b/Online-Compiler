import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from django.test import SimpleTestCase, RequestFactory
from workbench.schema_history_reader import schema_history_response

class SchemaHistoryReaderTests(SimpleTestCase):
    def request(self,method='get',data=None):
        request=getattr(RequestFactory(),method)('/api/compiler/history',data or {})
        request.user=SimpleNamespace(pk=42,username='learner',student_number='',is_active=True,get_full_name=lambda:'Learner')
        return request
    def test_disconnected_does_not_read_portal_history(self):
        with patch('workbench.views.current_oracle_session',return_value=None):
            self.assertEqual(schema_history_response(self.request()).status_code,409)
    def test_bound_user_filter_pagination_and_lob(self):
        connection=MagicMock();cursor=connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect=[(3,),(1,)]
        lob=MagicMock();lob.read.return_value='select 1 from dual'
        cursor.__iter__.return_value=iter([(12,datetime(2026,11,15,tzinfo=timezone.utc),'SQL*Plus',lob,7,1)])
        session={'settings':{'user':'DEMO','password':'private','connectString':'db/service'}}
        with patch('workbench.views.current_oracle_session',return_value=session),patch('workbench.views.connect_options',side_effect=lambda x:x),patch('workbench.views.open_oracle_connection',return_value=connection):
            response=schema_history_response(self.request(data={'search':"test' OR 1=1",'sort':'bad-column'}))
        data=json.loads(response.content)
        self.assertEqual(data['historyTable'],'PORTAL_SQL_HISTORY')
        self.assertEqual(data['records'][0]['sql'],'select 1 from dual')
        self.assertEqual(data['todayCounts']['successful'],3)
        query,binds=cursor.execute.call_args.args
        self.assertIn('PORTAL_USER = :portal_user',query)
        self.assertEqual(binds['portal_user'],'learner')
        self.assertEqual(binds['search'],"test' or 1=1")
        self.assertNotIn("test'",query)
        connection.commit.assert_not_called()
        connection.close.assert_called_once()
    def test_delete_denied(self):
        self.assertEqual(schema_history_response(self.request('delete')).status_code,403)
    def test_invalid_date_rejected_before_open(self):
        with patch('workbench.views.current_oracle_session',return_value={'settings':{'user':'DEMO'}}),patch('workbench.views.open_oracle_connection') as opener:
            self.assertEqual(schema_history_response(self.request(data={'from':'bad'})).status_code,400)
            opener.assert_not_called()
    def test_connection_failure_not_silent_fallback(self):
        with patch('workbench.views.current_oracle_session',return_value={'settings':{}}):
            self.assertEqual(schema_history_response(self.request()).status_code,409)
