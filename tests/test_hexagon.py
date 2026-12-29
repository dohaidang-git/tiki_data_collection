"""Run the use case without SQLite, network, filesystem or external dependencies."""
from pathlib import Path
import sys
from unittest.mock import Mock, call
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tiki_pipeline.application.collect import run
from tiki_pipeline.domain.policy import retry_delay

store, export, notice, control = Mock(), Mock(), Mock(), Mock()
store.saved.return_value = 999
store.has_errors.return_value = False
control.reason, control.attempts = None, 1
events = Mock()
events.attach_mock(store.commit, 'commit')
events.attach_mock(export.publish, 'publish')
assert run(lambda: [(7, '{}', None, 'fixture')], store, export, notice,
           control, None, todo=1, rate=1, show_sources=False,
           directory='memory', emit=Mock()) == 0
assert events.mock_calls == [call.commit(), call.publish(1), call.commit()]
store.record.assert_called_once_with(7, '{}', None, 1000, 'fixture')
assert [retry_delay(n,None,0) for n in (1,2,3)] == [5,10,15]
assert retry_delay(1,429,180) == 180
print('PASS alternate source, commit order and retry policy')
